"""Ensaio de reinício (R06/R07): cada passo corre num processo Python novo.

Usa uma base de dados SQLite temporária; não toca na db.sqlite3 do projeto.
Correr dentro de src/web:  python ensaio_reinicio.py
"""

import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

WEB = Path(__file__).resolve().parent
EVIDENCIA = WEB.parent / "r04_mqtt" / "docs" / "evidencia" / "uplinks_reais_completo.jsonl"
CONTAR = ("from observacoes.models import Observacao, Tentativa;"
          "print(Observacao.objects.count(), Tentativa.objects.count())")


def main() -> int:
    with tempfile.TemporaryDirectory() as pasta:
        ambiente = {**os.environ, "DB_ENGINE": "sqlite", "SQLITE_PATH": str(Path(pasta) / "ensaio.sqlite3")}

        def gerir(*argumentos: str) -> str:
            r = subprocess.run([sys.executable, "manage.py", *argumentos], cwd=WEB, env=ambiente,
                               capture_output=True, text=True, check=True)
            return r.stdout.strip().splitlines()[-1]

        importar = ("importar_jsonl", str(EVIDENCIA), "--origem", "real")
        subprocess.run([sys.executable, "manage.py", "migrate", "-v0", "--noinput"],
                       cwd=WEB, env=ambiente, check=True)
        print("Data (UTC):", datetime.now(timezone.utc).isoformat(timespec="seconds"))
        print("1. primeira importação:", gerir(*importar))
        antes = gerir("shell", "-c", CONTAR).split()
        print("2. novo processo, observações/tentativas:", antes)
        print("3. repetir importação:", gerir(*importar))
        depois = gerir("shell", "-c", CONTAR).split()
        print("4. novo processo, observações/tentativas:", depois)

    ok = antes[0] == depois[0] != "0"
    print("RESULTADO:", "OK" if ok else "FALHOU")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
