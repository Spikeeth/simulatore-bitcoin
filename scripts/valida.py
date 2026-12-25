"""Controlla che i JSON indicati siano leggibili e completi, prima di salvarli su GitHub.
Uso: python scripts/valida.py file.json ...
"""
import json, os, sys

# Senza questi campi, del tipo giusto e non vuoti, il file non serve al report né alla pagina.
OBBLIGATORI = {'report.json': {'updated': str, 'price': (int, float), 'levels': list, 'groups': list}, 'history.json': {'p': list}}


def _vietato(x):
    raise ValueError(f'{x} non ammesso')  # Python accetta NaN e Infinity, il browser no


def controlla(testo, nome):
    """Restituisce i dati; ValueError se il testo non è JSON valido o mancano i campi obbligatori."""
    data = json.loads(testo, parse_constant=_vietato)
    if not isinstance(data, dict): raise ValueError('formato inatteso')
    campi = OBBLIGATORI.get(os.path.basename(nome), {})
    errati = [k for k, tipo in campi.items() if not data.get(k) or data[k] is True or not isinstance(data[k], tipo)]
    if errati: raise ValueError('campi mancanti o errati: ' + ', '.join(errati))
    return data


if __name__ == '__main__':
    rotti = []
    for nome in sys.argv[1:]:
        try:
            with open(nome, encoding='utf-8') as f: controlla(f.read(), nome)
        except (OSError, ValueError) as e: rotti.append(f'{nome} ({type(e).__name__}: {e})')
    if rotti: sys.exit('File non validi, non si salva: ' + '; '.join(rotti))
