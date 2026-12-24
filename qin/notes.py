"""The tune as events, read from the text score in ../music."""
import os,qinpu
_P=qinpu.parse(os.environ.get('QIN',qinpu.SCORE));OPEN=_P['open'];LEAD=1.0
def events():return [dict(e) for e in _P['ev']],_P['end']
def damps():return _P['damps']
