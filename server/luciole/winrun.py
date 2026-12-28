"""Lanceur du serveur sous Windows (lancé par la tâche planifiée « Luciole », sans fenêtre, avec pythonw.exe).

Il prépare l'environnement (configuration dans C:\\ProgramData\\Luciole, ffmpeg à côté), écrit le journal dans
luciole.log, et relance le serveur quand la page web demande un redémarrage (le serveur sort avec le code 3).
Remplace l'ancien couple luciole.cmd + luciole.vbs, qui ressemblait trop à un script caché pour les antivirus.
"""
import os
import subprocess
import sys
import time

CREATE_NO_WINDOW = 0x08000000


def main():
    root = os.path.join(os.environ.get("PROGRAMDATA") or "C:\\ProgramData", "Luciole")
    app = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
               LUCIOLE_CONFIG=os.environ.get("LUCIOLE_CONFIG") or os.path.join(root, "config.toml"))
    env["PATH"] = os.path.join(root, "ffmpeg", "bin") + os.pathsep + env.get("PATH", "")
    log = os.path.join(root, "luciole.log")
    while True:
        try:                                     # le journal ne grossit pas sans fin : 10 Mo, puis luciole.log.1
            if os.path.getsize(log) > 10_000_000:
                os.replace(log, log + ".1")
        except OSError:
            pass
        with open(log, "ab") as out:
            out.write(("\n--- démarrage %s ---\n" % time.strftime("%Y-%m-%d %H:%M:%S")).encode("utf-8"))
            out.flush()
            code = subprocess.call([sys.executable, "-m", "luciole.server"], cwd=app, env=env,
                                   stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                   creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)
        if code != 3:                            # 3 : redémarrage demandé par la page web
            sys.exit(code)
        time.sleep(1)


if __name__ == "__main__":
    main()
