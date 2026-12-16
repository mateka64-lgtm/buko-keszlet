from dbfread import DBF
def load(path):
    return DBF(path, encoding='cp1250', ignore_missing_memofile=True, char_decode_errors='replace')
