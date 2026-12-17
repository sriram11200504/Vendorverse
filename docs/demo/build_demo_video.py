"""Build the narrated VendorSense demo video from screen captures + macOS text-to-speech.

    python3 docs/demo/build_demo_video.py --frames <dir with s01..s14.png> [--voice "Samantha"] [--rate 168]

Needs: macOS `say`, ffmpeg/ffprobe. Output: docs/demo/VendorSense_demo.mp4 (+ .srt subtitles, + narration .txt).
Tip: for an even more natural voice, download a "Premium" voice in System Settings > Accessibility > Spoken Content
(e.g. "Ava (Premium)" or "Zoe (Premium)") and pass it with --voice.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

# (frame, zoom focus x, y as 0-1, narration). [[slnc N]] = pause of N ms. Spoken spellings keep the voice natural.
SCENES = [
    ("s01", 0.5, 0.3,
     "Hi there! [[slnc 250]] Let me show you Vendor Sense. [[slnc 400]] "
     "Picture the accounts payable desk at a busy factory in Hyderabad. Hundreds of vendor invoices, every single month. "
     "[[slnc 250]] And honestly? The same small mistakes, again and again. [[slnc 300]] "
     "Vendor Sense is an A I agent that remembers how your team fixed each one, so you never have to solve the same problem twice."),
    ("s01", 0.78, 0.32,
     "This is the command centre. [[slnc 250]] Up here is the leakage shield. "
     "It's the money your team has actually protected: credit notes recovered, and invoices blocked. "
     "[[slnc 250]] And every rupee you see here was confirmed by a person. Not guessed by the A I."),
    ("s02", 0.5, 0.35,
     "Just below, the invoices that need you right now. [[slnc 250]] See these purple tags? "
     "They mean, I've seen this before. [[slnc 200]] The agent spotted a pattern from that vendor's own history."),
    ("s03", 0.4, 0.3,
     "Getting an invoice in is easy. Just drop in a P D F. [[slnc 250]] "
     "Vendor Sense reads it, works out who the vendor is, and checks every line against the purchase order and the goods receipt. "
     "[[slnc 250]] That check is plain, exact maths. The A I never does the arithmetic."),
    ("s04", 0.45, 0.35,
     "Here's an invoice from Godavari Packaging. They've added a freight charge of seven thousand six hundred rupees. "
     "[[slnc 300]] Now look at this banner. [[slnc 200]] Day-zhah voo. "
     "Godavari has done this before, and last time, they had to issue a credit note."),
    ("s05", 0.5, 0.4,
     "So, let's ask the agent to investigate. [[slnc 250]] It pulls Godavari's history from Hindsight, its long term memory. "
     "[[slnc 250]] On the left, what the A I would say with no memory. On the right, what it says when it remembers. "
     "[[slnc 200]] Same invoice, very different confidence."),
    ("s06", 0.5, 0.4,
     "It explains why, in plain words. It gives your team a short checklist. "
     "[[slnc 200]] It even drafts the email to the vendor for you. [[slnc 300]] But it never, ever approves anything on its own."),
    ("s07", 0.4, 0.4,
     "A person always makes the final call. [[slnc 250]] And only that human-verified outcome is saved to memory. "
     "So the agent learns from real facts, not from its own guesses."),
    ("s08", 0.5, 0.3,
     "Now, what if an invoice comes from a vendor we've never seen before? [[slnc 250]] "
     "Vendor Sense doesn't guess. [[slnc 150]] It flags it, and offers to add them properly."),
    ("s09", 0.45, 0.45,
     "It fills in the details straight from the P D F. Name, G S T number, address, even the vendor's own code. "
     "[[slnc 250]] Then it runs safety checks. Is the G S T number valid? Is this company already registered under another name?"),
    ("s10", 0.45, 0.75,
     "You fill in what the invoice can't tell you, [[slnc 150]] and you approve it. "
     "[[slnc 250]] Any purchase orders waiting for this vendor get attached, and from that moment on, the vendor has a memory."),
    ("s11", 0.5, 0.4,
     "Every vendor gets a behaviour D N A. [[slnc 200]] A watch score that tells you, at a glance, who deserves a closer look. "
     "[[slnc 200]] Each little tile is one invoice. When the same colour keeps coming back, that's a habit."),
    ("s12", 0.5, 0.35,
     "Open a vendor, and you get their whole story. Every invoice, every mistake, every fix. "
     "[[slnc 250]] And with one click, a handover playbook. Perfect for when a new colleague joins the team."),
    ("s13", 0.45, 0.4,
     "You can even just ask. [[slnc 200]] What should I watch out for with Godavari? "
     "[[slnc 250]] And it answers from real past cases, with the sources right there, so you can check them yourself."),
    ("s14", 0.5, 0.4,
     "And nothing is hidden. The memory inspector shows exactly what was saved, when it was recalled, "
     "and whether it changed the advice. [[slnc 200]] Even the failures are shown."),
    ("s01", 0.5, 0.3,
     "So that's Vendor Sense. [[slnc 250]] It reads. It checks. It remembers. [[slnc 300]] "
     "Your team stays in control, and the same mistake never costs you twice. [[slnc 300]] Thanks for watching!"),
]

FPS = 30
XF = 0.6           # crossfade seconds
LEAD, TAIL = 0.5, 0.9  # silence before / after each narration inside its scene


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, capture_output=True)


def duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         check=True, capture_output=True, text=True).stdout
    return float(out.strip())


def plain(text: str) -> str:
    t = re.sub(r"\[\[[^\]]*\]\]\s*", "", text)
    for a, b in [("Vendor Sense", "VendorSense"), ("A I", "AI"), ("P D F", "PDF"), ("D N A", "DNA"), ("A P ", "AP "),
                 ("G S T number", "GSTIN"), ("Day-zhah voo", "Déjà vu"), ("seven thousand six hundred rupees", "₹7,600")]:
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t).strip()


def srt_time(s: float) -> str:
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", required=True, type=Path)
    ap.add_argument("--voice", default="Samantha")
    ap.add_argument("--rate", type=int, default=168)
    ap.add_argument("--out", type=Path, default=HERE / "VendorSense_demo.mp4")
    a = ap.parse_args()

    work = Path(tempfile.mkdtemp(prefix="vsdemo-"))
    clips, audios, lens = [], [], []
    for i, (frame, fx, fy, text) in enumerate(SCENES):
        aiff = work / f"a{i:02d}.aiff"
        run(["say", "-v", a.voice, "-r", str(a.rate), "-o", str(aiff), text])
        wav = work / f"a{i:02d}.wav"
        run(["ffmpeg", "-y", "-i", str(aiff), "-ar", "48000", "-ac", "2", str(wav)])
        d = duration(wav)
        L = LEAD + d + TAIL + XF
        n = int(L * FPS)
        # gentle Ken Burns zoom toward the focus point (render at 2x for smooth sub-pixel motion)
        z = f"min(1+0.07*on/{n},1.07)"
        vf = (f"scale=3840:2160,zoompan=z='{z}':x='(iw-iw/zoom)*{fx}':y='(ih-ih/zoom)*{fy}':d={n}:s=1920x1080:fps={FPS},"
              f"format=yuv420p")
        clip = work / f"v{i:02d}.mp4"
        run(["ffmpeg", "-y", "-loop", "1", "-i", str(a.frames / f"{frame}.png"), "-vf", vf, "-frames:v", str(n),
             "-c:v", "libx264", "-preset", "medium", "-crf", "18", str(clip)])
        clips.append(clip); audios.append(wav); lens.append(n / FPS)

    # video: chain crossfades
    inputs, fc, prev, t = [], [], "[0:v]", 0.0
    for c in clips:
        inputs += ["-i", str(c)]
    starts = [0.0]
    for i in range(1, len(clips)):
        t += lens[i - 1] - XF
        starts.append(t)
        out = f"[x{i}]"
        fc.append(f"{prev}[{i}:v]xfade=transition=fade:duration={XF}:offset={t:.3f}{out}")
        prev = out
    total = starts[-1] + lens[-1]
    # audio: each narration placed LEAD seconds after its scene starts
    for j, w in enumerate(audios):
        inputs += ["-i", str(w)]
        k = len(clips) + j
        fc.append(f"[{k}:a]adelay={int((starts[j] + LEAD) * 1000)}|{int((starts[j] + LEAD) * 1000)}[d{j}]")
    fc.append("".join(f"[d{j}]" for j in range(len(audios))) + f"amix=inputs={len(audios)}:normalize=0,"
              f"afade=t=out:st={total - 1.5:.2f}:d=1.5[aout]")
    fc.append(f"{prev}fade=t=in:st=0:d=0.8,fade=t=out:st={total - 1.2:.2f}:d=1.2[vout]")

    # subtitles: one cue per sentence, spread across each narration by length
    cues = []
    for j, (_, _, _, text) in enumerate(SCENES):
        sents = [s for s in re.split(r"(?<=[.!?])\s+", plain(text)) if s]
        d = duration(audios[j]); t0 = starts[j] + LEAD
        tot = sum(len(s) for s in sents)
        for s in sents:
            dt = d * len(s) / tot
            cues.append((t0, t0 + dt, s)); t0 += dt
    srt = a.out.with_suffix(".srt")
    srt.write_text("\n".join(f"{i}\n{srt_time(s)} --> {srt_time(e)}\n{txt}\n" for i, (s, e, txt) in enumerate(cues, 1)), encoding="utf-8")
    a.out.with_name("VendorSense_demo_script.txt").write_text(
        "\n\n".join(f"Scene {i + 1} ({f}):\n{plain(t)}" for i, (f, _, _, t) in enumerate(SCENES)), encoding="utf-8")

    run(["ffmpeg", "-y", *inputs, "-i", str(srt), "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
         "-map", f"{len(clips) + len(audios)}:s", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng", "-movflags", "+faststart",
         "-t", f"{total:.2f}", str(a.out)])
    print(f"Wrote {a.out} ({total:.1f}s), {srt.name}")


if __name__ == "__main__":
    main()
