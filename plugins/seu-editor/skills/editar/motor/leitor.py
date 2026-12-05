"""O leitor de português (Whisper), no jeito mais rápido que o computador permite.

- Mac com chip Apple (M1, M2, M3, M4): mlx-whisper, que roda na parte gráfica do chip
  (3 a 5 vezes mais rápido que no processador).
- Qualquer outro computador, ou se o mlx falhar: faster-whisper, como sempre foi.

Os dois devolvem a mesma coisa (segmentos com .words, cada palavra com .word, .start,
.end e .probability), então o resto da ferramenta não precisa saber qual está rodando.
SEU_EDITOR_LEITOR=faster força o faster-whisper.
"""

import os
import platform
from types import SimpleNamespace

MLX_MODELOS = {
    "large-v3-turbo": "mlx-community/whisper-large-v3-turbo",
    "large-v3": "mlx-community/whisper-large-v3-mlx",
    "small": "mlx-community/whisper-small-mlx",
    "medium": "mlx-community/whisper-medium-mlx",
}


def mac_com_chip_apple():
    return platform.system() == "Darwin" and platform.machine() in ("arm64", "aarch64")


class _LeitorMLX:
    """Adapta o mlx-whisper pra mesma cara do faster-whisper."""
    nome = "mlx (chip Apple)"

    def __init__(self, modelo, dir_modelos=None, log=print):
        import mlx_whisper  # noqa: F401  (falha cedo se não estiver instalado)
        self._mlx = mlx_whisper
        self._repo = MLX_MODELOS.get(modelo, modelo)
        self._modelo, self._dir, self._log = modelo, dir_modelos, log
        self._reserva = None

    def transcribe(self, audio, **kw):
        if self._reserva is not None:
            return self._reserva.transcribe(audio, **kw)
        try:
            return self._mlx_transcribe(audio, **kw)
        except Exception as e:
            # falhou no meio (download, memória): segue no faster-whisper sem parar a edição
            self._log(f"leitor mlx falhou ({e}); continuando no faster-whisper")
            self._reserva = _LeitorFaster(self._modelo, self._dir)
            return self._reserva.transcribe(audio, **kw)

    def _mlx_transcribe(self, audio, language="pt", word_timestamps=True, initial_prompt=None,
                        condition_on_previous_text=False, vad_filter=False, **_ignorado):
        import numpy as np
        if not isinstance(audio, str):
            audio = np.asarray(audio, dtype=np.float32)
        r = self._mlx.transcribe(audio, path_or_hf_repo=self._repo, language=language,
                                 word_timestamps=word_timestamps, initial_prompt=initial_prompt,
                                 condition_on_previous_text=condition_on_previous_text,
                                 # sem detector de voz no mlx: isto evita frase inventada em silêncio
                                 hallucination_silence_threshold=2.0 if vad_filter else None,
                                 verbose=None)
        segs = []
        for s in r.get("segments", []):
            palavras = [SimpleNamespace(word=w.get("word", ""), start=float(w.get("start", 0)),
                                        end=float(w.get("end", 0)), probability=float(w.get("probability", 1)))
                        for w in s.get("words") or []]
            segs.append(SimpleNamespace(start=float(s.get("start", 0)), end=float(s.get("end", 0)),
                                        text=s.get("text", ""), words=palavras))
        return segs, SimpleNamespace(language=language)


class _LeitorFaster:
    nome = "faster-whisper (processador)"

    def __init__(self, modelo, dir_modelos=None):
        from faster_whisper import WhisperModel
        self._m = WhisperModel(modelo, device="auto", compute_type="int8", download_root=dir_modelos)

    def transcribe(self, audio, **kw):
        return self._m.transcribe(audio, **kw)


def abrir(modelo="large-v3-turbo", dir_modelos=None, log=print):
    if mac_com_chip_apple() and os.environ.get("SEU_EDITOR_LEITOR") != "faster":
        try:
            leitor = _LeitorMLX(modelo, dir_modelos, log)
            log("leitor: mlx no chip Apple")
            return leitor
        except Exception as e:
            log(f"leitor mlx indisponível ({e}); usando o faster-whisper")
    return _LeitorFaster(modelo, dir_modelos)
