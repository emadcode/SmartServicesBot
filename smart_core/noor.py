"""Server-only provider routing. Only model identifiers are editable in the browser."""
import asyncio
import base64
import io
import json
import os
import re
import time
import wave
from pathlib import Path
from threading import RLock
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter

_ORIG_REQUESTS_POST = requests.post
_HTTP_SESSION = requests.Session()
_HTTP_ADAPTER = HTTPAdapter(pool_connections=10, pool_maxsize=10)
_HTTP_SESSION.mount('https://', _HTTP_ADAPTER)
_HTTP_SESSION.mount('http://', _HTTP_ADAPTER)

CHOICES = {
    'brain': ['auto', 'groq', 'gemini-3.5-flash-lite', 'gemini-2.5-flash', 'gemini-2.5-pro', 'gpt-4o-mini', 'gpt-4o',
              'claude-sonnet-4-20250514', 'claude-3-5-sonnet-20241022', 'openrouter', 'custom'],
    'speech': ['auto', 'eleven_multilingual_v2', 'eleven_flash_v2_5', 'gpt-4o-mini-tts',
               'Aoede', 'Kore', 'Leda', 'Zephyr', 'ar-EG-SalmaNeural', 'en-US-JennyNeural'],
    'listen': ['auto', 'gemini', 'whisper-1', 'groq', 'deepgram', 'local-whisper']
}
LOCK = RLock()
STATUS = {}
LAST_ERRORS = {}
_WORKING_GEMINI_BRAIN = None


def vendor(model):
    for prefix, name in [('gpt-', 'OPENAI'), ('whisper-', 'OPENAI'), ('claude-', 'ANTHROPIC'),
                         ('eleven_', 'ELEVENLABS'), ('gemini', 'GEMINI')]:
        if model.startswith(prefix):
            return name
    return {'local-whisper':'LOCAL', 'custom': 'CUSTOM_AI', 'openrouter': 'OPENROUTER', 'groq': 'GROQ',
            'deepgram': 'DEEPGRAM', 'ar-EG-SalmaNeural': 'EDGE', 'en-US-JennyNeural': 'EDGE'}.get(model, 'GEMINI')


def key(name, settings):
    return (os.getenv(name + '_API_KEY') or settings.get(name.lower() + '_api_key') or '').strip()


def available(name, settings):
    if name == 'LOCAL':
        from importlib.util import find_spec
        return find_spec('faster_whisper') is not None
    if name == 'EDGE':
        return True
    if name == 'CUSTOM_AI':
        url = urlparse(os.getenv('CUSTOM_AI_BASE_URL', ''))
        if url.scheme != 'https' or not url.hostname or url.username or not os.getenv('CUSTOM_AI_MODEL'):
            return False
    return bool(key(name, settings))


def preferences(folder, updates=None):
    path = Path(folder) / 'noor_providers.json'
    with LOCK:
        data = json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
        result = {k: data.get(k) if data.get(k) in vals else 'auto' for k, vals in CHOICES.items()}
        if updates is not None:
            if not isinstance(updates, dict) or any(k not in CHOICES or v not in CHOICES[k] for k,v in updates.items()):
                raise ValueError('unsupported choice')
            result.update(updates)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps(result), encoding='utf8')
            tmp.replace(path)
        return result


def post(url, token, timeout, headers=None, **kwargs):
    conn_t = min(6, max(2, timeout))
    poster = _HTTP_SESSION.post if requests.post is _ORIG_REQUESTS_POST else requests.post
    response = poster(url, headers=headers or {'Authorization': 'Bearer ' + token},
                      allow_redirects=False, timeout=(conn_t, timeout), **kwargs)
    if response.status_code != 200:
        error = ValueError('provider failed')
        error.status_code = response.status_code
        raise error
    return response


def google(model, token, parts, timeout, **config):
    payload = dict(contents=[dict(parts=parts)], generationConfig=config)
    result = post('https://generativelanguage.googleapis.com/v1beta/models/' + model + ':generateContent',
                  token, timeout, headers={'x-goog-api-key': token}, json=payload).json()
    cands = result.get('candidates') if isinstance(result, dict) else None
    if not isinstance(cands, list) or not cands:
        raise ValueError('empty candidates')
    content = (cands[0] or {}).get('content') if isinstance(cands[0], dict) else None
    out_parts = content.get('parts') if isinstance(content, dict) else None
    if not isinstance(out_parts, list) or not out_parts:
        raise ValueError('empty parts')
    return out_parts


def brain(model, token, timeout, prompt, max_tokens=640):
    global _WORKING_GEMINI_BRAIN
    if model.startswith('gemini'):
        raw_order = []
        if _WORKING_GEMINI_BRAIN and model in ('gemini-2.5-flash', 'gemini-3.5-flash-lite'):
            raw_order.append(_WORKING_GEMINI_BRAIN)
        raw_order.append(model)
        raw_order.extend(('gemini-2.5-flash', 'gemini-2.0-flash', 'gemini-flash-latest'))
        candidates = []
        for gm in raw_order:
            if gm not in candidates:
                candidates.append(gm)
        deadline = time.monotonic() + max(2.0, float(timeout))
        last_exc = None
        for idx, gm in enumerate(candidates):
            rem = deadline - time.monotonic()
            if rem < 1.0:
                break
            slice_t = min(9.0, rem) if idx < len(candidates) - 1 else rem
            try:
                cfg = dict(maxOutputTokens=max_tokens)
                if '2.5-flash' in gm:
                    cfg['thinkingConfig'] = {'thinkingBudget': 0}
                parts = google(gm, token, [{'text': prompt}], slice_t, **cfg)
                txt = ''.join(p.get('text', '') for p in parts if isinstance(p, dict) and not p.get('thought')).strip()
                if txt:
                    with LOCK:
                        _WORKING_GEMINI_BRAIN = gm
                    return txt
                raise ValueError('empty response')
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_exc = exc
                continue
            except Exception as exc:
                last_exc = exc
                if getattr(exc, 'status_code', None) in (404, 503):
                    continue
                raise
        raise last_exc
    messages = [{'role': 'user', 'content': prompt}]
    if model.startswith('claude'):
        resp = post('https://api.anthropic.com/v1/messages', token, timeout,
                    headers={'x-api-key': token, 'anthropic-version': '2023-06-01'},
                    json=dict(model=model, messages=messages, max_tokens=max_tokens))
        blocks = resp.json().get('content') or [{}]
        return ((blocks[0] or {}).get('text') or '').strip()
    url = 'https://api.openai.com/v1'
    if model == 'groq':
        url = 'https://api.groq.com/openai/v1'
        # Keep saved memories and previous conversations out of this opt-in provider.
        prefix, _, tail = prompt.partition('SAVED_MEMORIES:')
        if _:
            snapshot = tail.partition('LIVE_DATABASE_SNAPSHOT:')[2].splitlines()
            question = prompt.rpartition('\n\nEmad: ')[2]
            prompt = prefix + '\n' + (snapshot[0] if snapshot else '') + '\n' + question
        prompt = re.sub(r'[\w.+-]+@[\w.-]+|(?<!\w)\+?\d{7,}|(?:gsk_|AIza|sk-)[\w-]+', '[خاص]', prompt)
        messages = [{'role':'user','content':prompt}]
        last_exc = None
        for gm in ('openai/gpt-oss-20b', 'llama-3.3-70b-versatile', 'llama-3.1-8b-instant'):
            try:
                resp = post(url + '/chat/completions', token, timeout,
                            json=dict(model=gm, messages=messages, max_tokens=max_tokens))
                choices = resp.json().get('choices') or [{}]
                content = ((choices[0] or {}).get('message') or {}).get('content') or ''
                if content.strip():
                    return content.strip()
                last_exc = ValueError('empty groq content')
                continue
            except Exception as exc:
                last_exc = exc
                if getattr(exc, 'status_code', None) in (400, 404):
                    continue
                raise
        if last_exc is not None:
            raise last_exc
        return ''
    elif model == 'openrouter':
        url, model = 'https://openrouter.ai/api/v1', os.getenv('OPENROUTER_MODEL') or 'openai/gpt-4o-mini'
    elif model == 'custom':
        url, model = os.environ['CUSTOM_AI_BASE_URL'].rstrip('/'), os.environ['CUSTOM_AI_MODEL']
    resp = post(url + '/chat/completions', token, timeout, json=dict(model=model, messages=messages, max_tokens=max_tokens))
    choices = resp.json().get('choices') or [{}]
    return (((choices[0] or {}).get('message') or {}).get('content') or '').strip()


def listen(model, token, timeout, raw, mime):
    if model == 'local-whisper':
        from .local_speech import transcribe
        return transcribe(raw,timeout)
    if model == 'gemini':
        last_exc = None
        for gm in ('gemini-2.5-flash', 'gemini-2.0-flash', 'gemini-flash-latest'):
            try:
                parts = google(gm, token, [
                    {'text': 'Transcribe speech verbatim, preserving Egyptian Arabic or English. No reply. For silence output [silence].'},
                    {'inline_data': {'mime_type': mime, 'data': base64.b64encode(raw).decode()}}
                ], timeout, temperature=0)
                return ((parts[0] or {}).get('text') or '').strip()
            except Exception as exc:
                last_exc = exc
                if getattr(exc, 'status_code', None) == 404:
                    continue
                raise
        raise last_exc
    if model == 'deepgram':
        resp = post('https://api.deepgram.com/v1/listen?model=nova-3&language=ar', token, timeout,
                    headers={'Authorization': 'Token '+token, 'Content-Type': mime}, data=raw)
        return resp.json()['results']['channels'][0]['alternatives'][0]['transcript'].strip()
    base = 'https://api.openai.com/v1' if model != 'groq' else 'https://api.groq.com/openai/v1'
    ext = {'audio/mp4':'m4a','audio/ogg':'ogg','audio/wav':'wav','audio/mpeg':'mp3'}.get(mime,'webm')
    resp = post(base+'/audio/transcriptions', token, timeout, files={'file':('voice.'+ext, raw, mime)},
                data={'model':'whisper-large-v3-turbo' if model == 'groq' else model, 'temperature':'0'})
    return resp.json()['text'].strip()


def speech(model, token, timeout, text, emotion='idle', fast=False):
    arabic = bool(re.search('[ء-ي]', text))
    tone = {
        'happy': 'Sound warm, upbeat, and lightly smiling.',
        'concerned': 'Sound calm, reassuring, empathetic, and steady.',
    }.get(str(emotion or 'idle').lower(), 'Sound warm, relaxed, and genuinely conversational.')
    style = ('Use natural everyday Cairo Egyptian Arabic (عامية مصرية لطيفة وبشرية).' if arabic
             else 'Use warm conversational American English.')
    style += (f' {tone} Speak like a smart female teammate chatting one-on-one, not a newsreader or robot. '
              'Use gentle natural pauses, smooth phrasing, subtle intonation shifts, and clear numbers. '
              'Read the transcript exactly as written without adding a greeting or extra words.')
    if model in ('ar-EG-SalmaNeural', 'en-US-JennyNeural'):
        import edge_tts
        async def synth():
            comm = edge_tts.Communicate(text, model, rate='+2%', pitch='+1Hz')
            return b''.join([m['data'] async for m in comm.stream() if m['type']=='audio'])
        return asyncio.run(asyncio.wait_for(synth(), timeout))
    if model.startswith('eleven'):
        vid = os.getenv('ELEVENLABS_VOICE_ID') or 'EXAVITQu4vr4xnSDxMaL'
        if not re.fullmatch('[a-zA-Z0-9_-]+', vid):
            return None
        el_model = 'eleven_flash_v2_5' if (fast and model == 'eleven_multilingual_v2') else model
        qs = '?optimize_streaming_latency=3&output_format=mp3_22050_32' if fast else '?optimize_streaming_latency=2&output_format=mp3_44100_64'
        el_payload = dict(
            text=text,
            model_id=el_model,
            voice_settings=dict(stability=0.42, similarity_boost=0.78,
                                style=0.35, use_speaker_boost=True)
        )
        try:
            return post('https://api.elevenlabs.io/v1/text-to-speech/' + vid + qs, token, timeout,
                        headers={'xi-api-key': token}, json=el_payload).content
        except Exception as exc:
            if el_model == 'eleven_flash_v2_5' and getattr(exc, 'status_code', None) in (400, 404):
                retry_payload = dict(el_payload, model_id='eleven_multilingual_v2')
                return post('https://api.elevenlabs.io/v1/text-to-speech/' + vid + qs, token, timeout,
                            headers={'xi-api-key': token}, json=retry_payload).content
            raise
    if model.startswith('gpt'):
        return post('https://api.openai.com/v1/audio/speech',token,timeout,
                    json=dict(model=model,voice='coral',input=text,
                              instructions=style)).content
    last_exc = None
    parts = None
    for g_model in ('gemini-2.5-flash-preview-tts', 'gemini-2.5-flash-tts'):
        try:
            parts = google(
                g_model, token,
                [{'text': style + '\nRead aloud only the following transcript:\n' + text}],
                timeout,
                responseModalities=['AUDIO'],
                speechConfig={'voiceConfig': {'prebuiltVoiceConfig': {'voiceName': model}}}
            )
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            if getattr(exc, 'status_code', None) == 404:
                continue
            raise
    if last_exc is not None:
        raise last_exc
    b64_audio = None
    for p in (parts or []):
        if isinstance(p, dict):
            inline = p.get('inlineData') or p.get('inline_data')
            if isinstance(inline, dict) and inline.get('data'):
                b64_audio = inline['data']
                break
    if not b64_audio:
        raise ValueError('empty audio')
    pcm = base64.b64decode(b64_audio)
    out = io.BytesIO()
    with wave.open(out,'wb') as stream:
        stream.setparams((1,2,24000,0,'NONE','NONE'))
        stream.writeframes(pcm)
    return out.getvalue()


def credentials(folder, updates=None):
    global _WORKING_GEMINI_BRAIN
    path = Path(folder)/'noor_credentials.json'
    with LOCK:
        data = json.loads(path.read_text()) if path.exists() else {}
        if updates is not None:
            allowed = {x.lower()+'_api_key' for x in ['OPENAI','GEMINI','ANTHROPIC','OPENROUTER','GROQ','DEEPGRAM','ELEVENLABS']}
            if not isinstance(updates,dict) or any(k not in allowed or not isinstance(v,str) or len(v)>1024 for k,v in updates.items()):
                raise ValueError('invalid credentials')
            data.update({k:v.strip() for k,v in updates.items() if v.strip()})
            tmp=path.with_suffix('.tmp')
            tmp.write_text(json.dumps(data))
            tmp.chmod(0o600)
            tmp.replace(path)
            _WORKING_GEMINI_BRAIN = None
        return data


def diagnose_speech(folder, settings, preferred, actual_engine):
    if not preferred or preferred == 'auto' or preferred == actual_engine:
        return None, None
    prov = vendor(preferred)
    cfg = dict(settings, **credentials(folder))
    if not available(prov, cfg):
        return 'missing_key', prov
    with LOCK:
        reason = LAST_ERRORS.get(('speech', preferred))
    return (reason or 'provider'), prov


def route(kind, folder, settings, *args, preferred=None, emotion='idle', fast=False, max_tokens=None):
    settings = dict(settings, **credentials(folder))
    model = preferences(folder)[kind]
    defaults = {'brain':['gemini-2.5-flash','gpt-4o-mini','claude-sonnet-4-20250514','openrouter','custom'],
                'listen':['groq','whisper-1','deepgram','gemini','local-whisper'],
                'speech':['eleven_multilingual_v2','gpt-4o-mini-tts','Aoede','ar-EG-SalmaNeural']}
    if kind == 'speech' and fast:
        defaults['speech'][0] = 'eleven_flash_v2_5'
    if kind == 'speech' and args and not re.search('[ء-ي]', args[0]):
        defaults['speech'][3] = 'en-US-JennyNeural'
    explicit = preferred if (preferred and preferred != 'auto' and preferred in CHOICES[kind]) else None
    end = time.monotonic() + (22 if kind == 'speech' else (24 if kind == 'brain' else 17))
    candidates = ([explicit] if explicit else []) + [model] + defaults[kind]
    tried=set()
    for option in candidates:
        if option=='auto':
            continue
        provider=vendor(option)
        if not available(provider,settings) or provider in tried:
            continue
        tried.add(provider)
        reason = 'empty'
        per_cap = (14 if (kind=='speech' and provider in ('GEMINI','ELEVENLABS','OPENAI'))
                   else (20 if kind=='brain' else (13 if provider=='LOCAL' else 7)))
        for attempt in range(2):
            left=end-time.monotonic()
            if left<1:
                return None,None
            try:
                fn = {'brain':brain,'listen':listen,'speech':speech}[kind]
                call_kwargs = {'emotion': emotion, 'fast': fast} if kind == 'speech' else ({'max_tokens': max_tokens} if (kind == 'brain' and max_tokens is not None) else {})
                value = fn(option, key(provider,settings), min(per_cap, left), *args, **call_kwargs)
                if kind=='speech' and (not value or len(value)<128):
                    raise ValueError('empty audio')
                if not value:
                    break
                with LOCK:
                    LAST_ERRORS.pop((kind, option), None)
                    STATUS[kind]={'model':option,'ok':True}
                return value,option
            except (requests.ConnectionError,requests.Timeout):
                reason = 'network'
                if attempt or time.monotonic()+12>end:
                    break
            except Exception as exc:
                status = getattr(exc, 'status_code', None)
                reason = {400:'invalid_request',401:'auth',403:'auth',404:'model',429:'quota'}.get(status,'provider')
                break
        with LOCK:
            LAST_ERRORS[(kind, option)] = reason
            STATUS[kind]={'model':option,'ok':False,'reason':reason}
    return None,None
