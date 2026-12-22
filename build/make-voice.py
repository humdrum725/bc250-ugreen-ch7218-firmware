#!/usr/bin/env python3
"""make-voice: speak tools/voice/clips.txt into tools/voice/NAME.opus (only needed after changing the text).

  python3 build/make-voice.py --piper PATH/piper --voice PATH/en_US-ljspeech-high.onnx

Needs Piper (https://github.com/OHF-Voice/piper1-gpl, `pip install piper-tts`) and ffmpeg. The shipped clips use the voice
en_US-ljspeech-high (https://huggingface.co/rhasspy/piper-voices): trained on the LJ Speech dataset, public domain.
Half a second of silence goes in front: Bluetooth and USB devices often swallow the start of a sound.
"""
import argparse, os, subprocess, tempfile
# loud and clear on small speakers (a game controller): no bass, more presence, strong limiting, peaks just under full scale
LOUD = ('highpass=f=220:p=2,equalizer=f=2800:t=q:w=0.9:g=4,loudnorm=I=-18:TP=-2,aresample=48000,'
        'volume=20dB,alimiter=limit=0.7:attack=2:release=40:level=false,adelay=500')
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--piper', default='piper'); ap.add_argument('--voice', required=True)
a = ap.parse_args()
V = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'voice')
for line in open(os.path.join(V, 'clips.txt')):
    if line.startswith('#') or ':' not in line: continue
    name, text = (s.strip() for s in line.split(':', 1))
    with tempfile.TemporaryDirectory() as t:
        wav = os.path.join(t, 'a.wav')
        subprocess.run([a.piper, '-m', a.voice, '-f', wav, '--length-scale', '1.1', '--sentence-silence', '0.35'],
                       input=text, text=True, check=True, stderr=subprocess.DEVNULL)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-af', LOUD, '-ar', '48000', '-ac', '1',
                        '-c:a', 'libopus', '-b:a', '48k', '-map_metadata', '-1', '-fflags', '+bitexact',
                        os.path.join(V, name + '.opus')], check=True)
    print(name)
