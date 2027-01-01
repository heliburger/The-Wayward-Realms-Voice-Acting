"""Turns a man's line into a woman's with the same accent: pitch up, mouth smaller. numpy only."""
import numpy as np


def womanize(x, sr, pitch=1.7, size=1.15):
    """Pitch-synchronous: one grain per beat of the voice, squeezed by 'size' and laid down 'pitch' times as often."""
    x = np.asarray(x, np.float64)
    n = len(x)
    hop, win, size_fft = sr // 200, int(.04 * sr), 4096
    if n < 2 * win:
        return x.astype(np.float32)
    lo, hi = sr // 400, sr // 60
    pad = np.pad(x, (win // 2, win))
    f = np.lib.stride_tricks.sliding_window_view(pad, win)[:n:hop]
    f = (f - f.mean(1, keepdims=True)) * np.hanning(win)
    a = np.fft.irfft(np.abs(np.fft.rfft(f, size_fft)) ** 2)[:, :hi + 1]
    w = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(win), size_fft)) ** 2)[:hi + 1]
    c = a / (a[:, :1] + 1e-9) / (w / w[0])
    c[:, :lo] = -1
    # the smoothest path through the likely beats, so the pitch never jumps an octave
    lags = np.arange(lo, hi + 1, 2)
    s = c[:, lags] - .15 * np.log2(lags / lo)
    jump = np.minimum(2.5 * np.abs(np.log2(lags[:, None] / lags[None])), .8)
    best, back = s[0], np.zeros(s.shape, int)
    for i in range(1, len(s)):
        t = best[None] - jump
        back[i] = t.argmax(1)
        best = t.max(1) + s[i]
    k = [int(best.argmax())]
    for i in range(len(s) - 1, 0, -1):
        k.append(back[i, k[-1]])
    k = np.array(k[::-1])
    lag, voiced = lags[k].astype(float), c[np.arange(len(k)), lags[k]] > .45
    lag = np.interp(np.arange(n), np.arange(len(lag)) * hop, lag)
    voiced = np.interp(np.arange(n), np.arange(len(voiced)) * hop, voiced) > .5
    # where each beat lies in the man's voice
    marks, t, was = [], 0.0, False
    while t < n - 1:
        i = int(t)
        L = lag[i] if voiced[i] else sr / 200
        if voiced[i]:
            r = int(L / 2 if not was else L / 5)
            b0 = max(0, i - r)
            seg = x[b0:i + r + 1]
            if len(seg):
                i = b0 + int(seg.argmax())
            if marks and i <= marks[-1]:
                i = marks[-1] + int(L)
        was = bool(voiced[min(int(t), n - 1)])
        marks.append(min(i, n - 1))
        t = i + L
    marks = np.array(marks)
    out, total, t = np.zeros(n + 4 * hi), np.zeros(n + 4 * hi), 0.0
    while t < n - 1:
        i = int(t)
        m = marks[np.abs(marks - t).argmin()] if len(marks) else i
        v = voiced[m]
        L = lag[m] if v else sr / 200
        z = size if v else 1.0
        h = int(L / z)
        g = np.interp(m + np.arange(-h, h + 1) * z, np.arange(n), x, left=0, right=0) * np.hanning(2 * h + 3)[1:-1]
        at = i - h
        cut = max(0, -at)
        out[at + cut:at + 2 * h + 1] += g[cut:]
        total[at + cut:at + 2 * h + 1] += np.hanning(2 * h + 3)[1 + cut:-1] if not v else 0
        t += L / pitch if v else L
    return out[:n].astype(np.float32)
