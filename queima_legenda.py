"""
Queima uma legenda .srt num vídeo, com ffmpeg.

    python queima_legenda.py <video_entrada> <legendas.srt> <saida.mp4>
                             [--inicio S] [--max 120] [--tamanho 18]

--inicio S   corta os S primeiros segundos do vídeo. Use quando a gravação
             começou antes de você apertar → para iniciar a narração: a .srt
             conta o tempo a partir desse aperto. Ex.: começou a gravar e
             apertou → 2,5 s depois -> --inicio 2.5
--max        duração máxima da saída, em segundos (padrão 120 = 2 min)
--tamanho    tamanho da letra (escala do libass: 18 ≈ 6 % da altura do vídeo)

Letra branca com contorno preto, centralizada embaixo. Vídeo em H.264 e áudio
em AAC, prontos para o PowerPoint.
"""
import argparse, json, os, shutil, subprocess, sys, tempfile


def duracao(caminho):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "json", caminho], capture_output=True, text=True)
        return float(json.loads(r.stdout)["format"]["duration"])
    except Exception:
        return None


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Queima a legenda .srt num vídeo (ffmpeg)")
    ap.add_argument("video")
    ap.add_argument("srt")
    ap.add_argument("saida")
    ap.add_argument("--inicio", type=float, default=0.0)
    ap.add_argument("--max", type=float, default=120.0)
    ap.add_argument("--tamanho", type=float, default=18.0)
    a = ap.parse_args()

    if shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg não encontrado no PATH")
    for c in (a.video, a.srt):
        if not os.path.isfile(c):
            raise SystemExit("arquivo não encontrado: %s" % c)
    video = os.path.abspath(a.video)
    saida = os.path.abspath(a.saida)
    os.makedirs(os.path.dirname(saida), exist_ok=True)

    d = duracao(video)
    if d is not None:
        resto = d - a.inicio
        print("vídeo: %.1f s; depois do corte inicial: %.1f s" % (d, resto))
        if resto > a.max:
            print("passa de %.0f s: a saída será cortada em %.0f s" % (a.max, a.max))

    estilo = ("FontName=Arial,FontSize=%g,PrimaryColour=&H00FFFFFF,"
              "OutlineColour=&H00000000,BackColour=&H80000000,BorderStyle=1,"
              "Outline=1.6,Shadow=0.6,Bold=0,Alignment=2,MarginV=16,"
              "MarginL=20,MarginR=20" % a.tamanho)
    # o filtro subtitles do ffmpeg se perde com "C:\..." no caminho; a legenda
    # vai para uma pasta temporária e o ffmpeg roda lá dentro, com nome simples
    with tempfile.TemporaryDirectory() as tmp:
        with open(a.srt, encoding="utf-8-sig") as f:
            texto = f.read()
        with open(os.path.join(tmp, "leg.srt"), "w", encoding="utf-8") as f:
            f.write(texto)
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning", "-stats"]
        if a.inicio > 0:
            cmd += ["-ss", "%.3f" % a.inicio]
        cmd += ["-i", video, "-t", "%.3f" % a.max,
                "-vf", "subtitles=leg.srt:charenc=UTF-8:force_style='%s'" % estilo,
                "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                "-movflags", "+faststart", saida]
        r = subprocess.run(cmd, cwd=tmp)
    if r.returncode != 0:
        raise SystemExit("ffmpeg falhou (código %d)" % r.returncode)
    d2 = duracao(saida)
    print("pronto: %s%s" % (saida, (" (%.1f s)" % d2) if d2 else ""))


if __name__ == "__main__":
    main()
