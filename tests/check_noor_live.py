"""Manual smoke test. No production data or customer audio."""
from tempfile import TemporaryDirectory
from smart_core import noor

with TemporaryDirectory() as folder:
    def run(kind, *args):
        result, engine = noor.route(kind, folder, {}, *args)
        print(kind, engine or 'unavailable', len(result or ''), flush=True)
        if not result:
            raise RuntimeError(kind+' unavailable')
        return result

    from smart_core.local_speech import warmup
    warmup()
    clip = run('speech', 'إنتي فين يا نور؟')
    words = run('listen', clip, 'audio/wav' if clip.startswith(b'RIFF') else 'audio/mpeg')
    if 'نور' not in words:
        raise RuntimeError('wake phrase not recognized')
    if not any(noor.available(noor.vendor(m), {}) for m in noor.CHOICES['brain'][1:]):
        print('No LLM configured in workflow. Checking local wake response only.')
        reply = 'أيوة يا عماد، أنا معاك أهو! عايز نعمل إيه؟'
    else:
        reply = run('brain', 'ردي بالمصري في جملة قصيرة على النداء ده: '+words)
    run('speech', reply)
