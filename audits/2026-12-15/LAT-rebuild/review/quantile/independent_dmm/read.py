"""Read directly from the original embedded JPEG. No interpolation."""
from PIL import Image
from pathlib import Path
from io import BytesIO
import numpy as np
def fig():
    data=Path('../../../literature/raw/dmm936pdf.pdf').read_bytes()
    start=data.index(b'\xff\xd8',data.index(b'/Height 1557/Length 478938'))
    out=Image.open(BytesIO(data[start:start+478938]))
    assert out.size==(2019,1557)
    return out
if __name__=='__main__':
    im=fig()
    im.crop((0,245,1320,725)).save('reading_EF.png')
def read():
    pix=255-np.asarray(fig().convert('L'),float)[245:725]
    def center(columns,rows):
        y=np.arange(rows[0],rows[1]+1)
        darkness=np.hstack([pix[y,a:b] for a,b in columns]).mean(1)
        return np.average(y,weights=darkness)
    axes={'E': ([(115,123)],[(53,58),(121,127),(189,195),(258,263),(327,332),(395,400)],np.arange(5,-1,-1)*.25),
          'F': ([(788,795)],[(53,58),(167,172),(281,286),(395,400)],np.arange(3,-1,-1)*50)}
    boxes={'E_WT': (340,[(300,305),(285,290),(277,282),(270,275),(265,269)],(275,285)),
           'E_SCA': (426,[(281,286),(265,270),(243,248),(209,214),(157,162)],(228,239)),
           'F_WT': (1013,[(280,285),(258,263),(241,246),(188,193),(166,171)],(223,234)),
           'F_SCA': (1098,[(310,315),(283,288),(247,252),(223,228),(182,187)],(245,256))}
    out={}
    for panel,(cols,rows,marks) in axes.items():
        pos=np.array([center(cols,s) for s in rows])
        slope,intercept=np.polyfit(pos,marks,1)
        for key,(x,regions,bonus) in boxes.items():
            if key[0]!=panel: continue
            bars=[(x-13,x-4),(x+4,x+13)]
            box=[(x-21,x-8),(x+8,x+21)]
            y=np.array([center(bars if i in (0,4) else box,r) for i,r in enumerate(regions)])
            # For overlapped means a small aperture includes the median. Only a visual cross-check.
            plus=center([(x-6,x+6)],bonus)
            out[key]={'ticks_y':pos+245,'slope':slope,'intercept':intercept-245*slope,
                      'y':y+245,'q':intercept+slope*y,'plus_y':plus+245,'plus':intercept+slope*plus}
    return out
if __name__=='__main__':
    import json
    a=read()
    text=json.dumps(a,default=lambda x:x.tolist(),indent=2)
    print(text)
    Path('reading.json').write_text(text+'\n')
