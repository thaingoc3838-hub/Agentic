"""VieNeu trong venv_tts. Xuất cụm giọng để tái sử dụng, hoặc tạo WAV độc lập."""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

if __package__:
    from .continuity import prepare_phrases
    from .prosody import SR, assemble, plan_phrases, trim_voice
else:  # python agents/a5_synth.py ...
    from continuity import prepare_phrases
    from prosody import SR, assemble, plan_phrases, trim_voice


def render_voices(phrases, ref_audio):
    from vieneu import Vieneu

    tts = Vieneu()
    if tts.sample_rate != SR:
        raise ValueError(f"VieNeu phải trả về {SR} Hz, hiện tại {tts.sample_rate} Hz.")
    voices = []
    for i, text in enumerate(phrases, start=1):
        print(f"VieNeu {i}/{len(phrases)}", flush=True)
        voices.append(np.asarray(tts.infer(text, ref_audio=ref_audio, denoise=True),
                                 dtype=np.float32).reshape(-1))
    return voices


def synth_poem(text, ref_audio, out_path, pause_line_ms=500, pause_stanza_ms=1800,
               pause_clause_ms=80, pause_couplet_ms=1200, pause_half_ms=200,
               even_rhythm=True, poem_type="luc_bat"):
    plan = plan_phrases(text, poem_type, even_rhythm)
    voices = [trim_voice(a) for a in render_voices([p[0] for p in plan], ref_audio)]
    voices, _ = prepare_phrases(voices, plan, SR)
    audio, _ = assemble(voices, plan, {
        "pause_line_ms": pause_line_ms, "pause_stanza_ms": pause_stanza_ms,
        "pause_clause_ms": pause_clause_ms, "pause_couplet_ms": pause_couplet_ms,
        "pause_half_ms": pause_half_ms,
    })
    sf.write(out_path, audio, SR)


if __name__ == "__main__":
    if sys.argv[1] == "--parts":
        _, _, script, ref, out = sys.argv
        phrases = json.loads(Path(script).read_text(encoding="utf-8"))
        np.savez(out, *render_voices(phrases, ref))
    else:
        poem_file, ref, out = sys.argv[1:4]
        params = [400, 1800, 80, 1200, 200]
        for i, value in enumerate(sys.argv[4:9]):
            params[i] = int(float(value))
        synth_poem(Path(poem_file).read_text(encoding="utf-8"), ref, out, *params,
                   even_rhythm=len(sys.argv) <= 9 or sys.argv[9] != "0")
