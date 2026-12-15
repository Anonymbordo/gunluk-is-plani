"""VoxCPM2 GGUF ses motorunu senin sesinle test eder ve süreyi ölçer (sonuç: results/logs/11_ses_motoru.log)."""
import os
import subprocess
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
env = dict(os.environ)
for line in (ROOT / ".private" / "ses_ayar.cmd").read_text(encoding="utf-8", errors="replace").splitlines():
    line = line.strip().removeprefix("set ").strip('"')
    if "=" in line and not line.startswith("PATH"):
        k, v = line.split("=", 1)
        env[k] = v
ref_wav = ROOT / ".private" / "voice" / "reference.wav"
ref_txt = (ROOT / ".private" / "voice" / "reference.txt").read_text(encoding="utf-8").strip()
out_dir = ROOT / ".private" / "voice_cache"
out_dir.mkdir(parents=True, exist_ok=True)
tests = {
    "kisa": "Son saat 16.00 yerine artık 14.00.",
    "uzun": "Satın Alma biriminden yeni bir e-posta geldi. BİLGE bunu Tedarikçi B teklifini onayla kartına bağladı. "
            "Finans hâlâ revize teklif belgesini bekliyor.",
}
for name, text in tests.items():
    out = out_dir / f"test_{name}.wav"
    tf, pf = out_dir / f"test_{name}.text.txt", out_dir / "test_prompt.txt"
    tf.write_text(text, encoding="utf-8")
    pf.write_text(ref_txt, encoding="utf-8")
    args = [env["GIP_VOXCPM_CLI"], "--prompt-wav", str(ref_wav), "--prompt-text-file", str(pf), "--text-file", str(tf),
            "-o", str(out),
            "--cfg", "2.0", "--timesteps", "10", env["GIP_VOXCPM_BASE"], env["GIP_VOXCPM_ACOUSTIC"]]
    t0 = time.perf_counter()
    r = subprocess.run(args, capture_output=True)
    secs = time.perf_counter() - t0
    if r.returncode != 0 or not out.exists():
        print(f"TEST {name}: HATA {r.returncode}", (r.stderr or r.stdout).decode("utf-8", "replace")[-800:])
        continue
    with wave.open(str(out)) as w:
        dur = w.getnframes() / w.getframerate()
    print(f"TEST {name}: {len(text)} karakter, ses {dur:.1f} sn, toplam {secs:.1f} sn (model yükleme dahil), RTF {secs/dur:.2f}")
    print((r.stderr or b"").decode("utf-8", "replace")[-600:])
sys.exit(0)
