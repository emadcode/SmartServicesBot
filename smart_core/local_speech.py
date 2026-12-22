"""CPU transcription for short admin commands. Audio remains in memory."""
import io
import os
from threading import Lock
from concurrent.futures import ThreadPoolExecutor, TimeoutError

_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='noor-local')
_gate = Lock()
_model = None


def warmup():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        _model = WhisperModel('small', device='cpu', compute_type='int8',
                              cpu_threads=max(2, min(4, os.cpu_count() or 2)))
    return _model


def _decode(raw):
    from faster_whisper.audio import decode_audio
    samples = decode_audio(io.BytesIO(raw), sampling_rate=16000)
    if len(samples) < 1600:
        return '[silence]'
    if len(samples) > 16000 * 32:
        return ''
    segments, _ = warmup().transcribe(
        samples, language='ar', beam_size=1, vad_filter=True, condition_on_previous_text=False,
        max_new_tokens=80, hotwords='يا نور نورا طلبات مدفوعات شحن عملاء خدمات أرباح بوت موقع إيموجي إعدادات',
    )
    text = ' '.join(s.text.strip() for s in segments if s.no_speech_prob < 0.65).strip()
    return text or '[silence]'


def transcribe(raw, timeout):
    if not _gate.acquire(blocking=False):
        return ''
    task = _pool.submit(_decode, raw)
    task.add_done_callback(lambda _: _gate.release())
    try:
        return task.result(timeout=timeout)
    except TimeoutError:
        return ''
