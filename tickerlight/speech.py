"""Local inference only. No microphone access, networking or audio file cache."""

import json
import os
import re
import subprocess
import tempfile
import threading
from pathlib import Path


_NUM = "零一二三四五六七八九"


def cn_number(value):
    """Preserve the exact fractional digits of a quote, including zeros."""
    whole, dot, fraction = str(value).partition(".")
    if len(whole) > 4 or (len(whole) > 1 and whole.startswith("0")):
        out = "".join(_NUM[int(x)] for x in whole)
    else:
        out = ""
        zero = False
        for i, v in enumerate(whole):
            n = int(v)
            power = len(whole) - i - 1
            if not n:
                zero = bool(out)
                continue
            if zero:
                out += "零"
            if n != 1 or power != 1 or out:
                out += _NUM[n]
            out += " 十百千"[power].strip()
            zero = False
        out = out or "零"
    if dot:
        out += "点" + "".join(_NUM[int(x)] for x in fraction)
    return out


def pronounce(text):
    text = re.sub(r"(?<=[0-9]),(?=[0-9]{3}(?![0-9]))", "", text[:320])
    text = re.sub(
        r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?(?!\d)",
        lambda m: f"{int(m[1])}点" + (f"{int(m[2])}分" if int(m[2]) else "整"),
        text,
    )
    text = re.sub(r"[^\w\s，。！？：、；+.%-]", " ", text)
    for code, word in {
        "OpenD": "富途",
        "USD": "美元",
        "HKD": "港元",
        "CNY": "人民币",
        "NVDA": "英伟达",
        "AAPL": "苹果",
        "ETF": "E T F",
        "GPU": "G P U",
        "AI": "A I",
    }.items():
        text = text.replace(code, word)
    text = re.sub(
        r"([+-]?)([0-9]+(?:\.[0-9]+)?)%",
        lambda m: {"-": "负", "+": "正", "": ""}[m[1]] + "百分之" + cn_number(m[2]),
        text,
    )
    return re.sub(r"[0-9]+(?:\.[0-9]+)?", lambda m: cn_number(m[0]), text)


def synth(text, rate=16000):
    """Render to mono PCM in a private temporary directory. No host playback."""
    text = pronounce(text)
    filters = (
        "highpass=f=190:p=2,equalizer=f=350:t=q:w=1:g=-4.0,"
        "equalizer=f=2500:t=q:w=1.1:g=2.8,lowpass=f=7900:p=2,"
        "aresample=" + str(rate) + ":filter_size=64,"
        "volume=2dB,alimiter=limit=0.71:level=false:latency=true"
    )
    with tempfile.TemporaryDirectory(prefix="tl-say-") as tmp:
        path = os.path.join(tmp, "out.aiff")
        subprocess.run(
            ["/usr/bin/say", "-v", "Tingting", "-r", "182", "-o", path, "--", text],
            timeout=12,
            check=True,
            capture_output=True,
        )
        return subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                path,
                "-af",
                filters,
                "-ar",
                str(rate),
                "-ac",
                "1",
                "-t",
                "40",
                "-f",
                "s16le",
                "-",
            ],
            timeout=8,
            check=True,
            capture_output=True,
        ).stdout


class Speech:
    def __init__(self, folder):
        import kaldi_native_fbank as kaldi
        import numpy as np
        import onnxruntime as ort

        self.np, self.kaldi = np, kaldi
        path = Path(folder)
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 3
        opt.inter_op_num_threads = 1
        self.asr = ort.InferenceSession(
            str(path / "model_quant.onnx"), opt, providers=["CPUExecutionProvider"]
        )
        self.tokens = json.loads((path / "tokens.json").read_text())
        self.shift, self.scale = [
            np.fromstring(s.split("[")[1].split("]")[0], sep=" ", dtype="float32")
            for s in (path / "am.mvn").read_text().splitlines()
            if s.startswith("<LearnRateCoef>")
        ]
        assert len(self.shift) == len(self.scale) == 560

    def hear(self, pcm):
        np = self.np
        wave = np.frombuffer(pcm, dtype="<i2").astype("float32")
        if len(wave) < 4800 or np.std(wave) < 30:
            return ""
        opt = self.kaldi.FbankOptions()
        opt.frame_opts.dither = 0
        opt.frame_opts.samp_freq = 16000
        opt.frame_opts.window_type = "hamming"
        opt.mel_opts.num_bins = 80
        bank = self.kaldi.OnlineFbank(opt)
        bank.accept_waveform(16000, wave.tolist())
        bank.input_finished()
        f = np.stack([bank.get_frame(i) for i in range(bank.num_frames_ready)])
        # SenseVoice stacks seven frames with a stride of six.
        pos = np.arange(0, len(f), 6)[:, None] + np.arange(-3, 4)
        x = (f[pos.clip(0, len(f) - 1)].reshape(-1, 560) + self.shift) * self.scale

        def param(v):
            return np.array([v], dtype=np.int32)

        logits, n = self.asr.run(
            None,
            dict(
                speech=x[None],
                speech_lengths=param(len(x)),
                language=param(3),
                textnorm=param(14),
            ),
        )
        ids = logits[0, : n[0]].argmax(-1)
        ids = ids[np.r_[True, ids[1:] != ids[:-1]]]
        text = "".join(self.tokens[i] for i in ids if i)
        if "<|nospeech|>" in text.lower():
            return ""
        return re.sub(r"<\|.*?\|>", "", text.replace("▁", " ")).strip()[:240]


class Chat:
    def __init__(self, folder):
        from llama_cpp import Llama

        self.lock = threading.Lock()
        self.llm = Llama(
            model_path=str(Path(folder) / "qwen.gguf"),
            n_ctx=3072,
            n_threads=4,
            n_gpu_layers=-1,
            verbose=False,
            chat_format="chatml",
        )

    def generate(self, instruction, data, limit=110):
        # No tools, templates from feeds, user-controlled system messages or network.
        payload = (
            json.dumps(data, ensure_ascii=False).replace("<", "＜").replace(">", "＞")
        )
        with self.lock:
            result = self.llm.create_chat_completion(
                messages=[
                    {"role": "system", "content": instruction},
                    {"role": "user", "content": payload},
                ],
                max_tokens=limit,
                temperature=0.1,
                stop=["<|im_end|>", "<|im_start|>"],
            )
        return result["choices"][0]["message"]["content"].strip()

    def choose(self, instruction, data, choices):
        """Pi provider. Constrain only the tool vocabulary, never the user's question."""
        from llama_cpp import LlamaGrammar

        grammar = LlamaGrammar.from_string(
            "root ::= "
            + " | ".join(json.dumps(s, ensure_ascii=False) for s in choices),
            verbose=False,
        )
        payload = (
            json.dumps(data, ensure_ascii=False).replace("<", "＜").replace(">", "＞")
        )
        with self.lock:
            reply = self.llm.create_chat_completion(
                messages=[
                    {"role": "system", "content": instruction},
                    {"role": "user", "content": payload},
                ],
                grammar=grammar,
                max_tokens=18,
                temperature=0,
                repeat_penalty=1.0,
            )
        name = reply["choices"][0]["message"]["content"].strip()
        if name not in choices:
            raise ValueError("模型未选出可用工具")
        return name
