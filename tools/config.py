"""Where the games and media are: paths.ini next to tools/ (see paths.example.ini), or the
environment (SHIZUKU_<KEY>, e.g. SHIZUKU_W95_GAME). A key that is set nowhere is None."""
import configparser, os
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
INI = os.path.join(ROOT, 'paths.ini')
_ini = None


def get(key, default=None):
    global _ini
    v = os.environ.get('SHIZUKU_' + key.upper())
    if v:
        return v
    if _ini is None:
        _ini = configparser.ConfigParser(interpolation=None)
        _ini.read(INI, encoding='utf-8')
    v = _ini.get('paths', key, fallback='').strip()
    return os.path.join(ROOT, os.path.expanduser(v)) if v else default


def pc98_hdi():
    """a PC-98 Shizuku hard disk image, Japanese or English (same music and graphics):
    pc98_hdi, else eng_hdi; None if neither is set"""
    return get('pc98_hdi') or get('eng_hdi')


def path(key, *rest):
    v = get(key)
    return os.path.join(v, *rest) if v else None
