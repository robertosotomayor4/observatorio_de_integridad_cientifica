"""Bloqueo temporal de productores históricos. No escribe ni consulta red."""
import gzip,json,sys
from pathlib import Path

def require_legacy(root):
    root=Path(root)
    try:
        with gzip.open(root/'data/openalex_full/manifest.json.gz','rt',encoding='utf8') as f: m=json.load(f)
        plain=root/'data/openalex_full/manifest.json'
        if 'integration_counts' in m or not plain.is_file(): raise ValueError('A14 o gzip-only: migrar productor antes de generar')
        if json.loads(plain.read_text(encoding='utf8'))!=m: raise ValueError('Manifiestos divergentes')
    except (OSError,ValueError,TypeError,EOFError) as e:
        print('BLOQUEADO:',e,file=sys.stderr);raise SystemExit(2)
    print('Precondición histórica conforme; no autoriza publicación.')
if __name__=='__main__':
    require_legacy(Path(__file__).resolve().parents[1])
