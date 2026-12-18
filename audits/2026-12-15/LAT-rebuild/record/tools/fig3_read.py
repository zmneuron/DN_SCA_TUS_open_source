"""Extract raster marks of DMM 10.1242/dmm.049514 Fig 3E; no estimate of individual data."""
from pathlib import Path
import numpy as np
from PIL import Image
import csv,sys

LEVELS = (.1,.25,.5,.75,.9)
PRINT={'WT':(33,12,.427,.054,526.), 'SCA3':(65,16,.599,.170,478.5)}
def extract(path):
    p=np.asarray(Image.open(path))
    assert p.shape==(1557,2019,3)
    dark=p.mean(axis=2)<160
    def center(a,b,y,w):
        v=dark[:,a:b].sum(axis=1)
        i=np.arange(y-w,y+w+1)
        return np.average(i,weights=v[i])
    ticks=np.array([center(111,123,y,4) for y in [300,369,437,506,574,643]])
    scale=np.polyfit(ticks,np.arange(5,-1,-1)*.25,1)
    assert np.max(np.abs(np.polyval(scale,ticks)-np.arange(5,-1,-1)*.25)) < .003
    # Windows exclude sidewalls, axis ticks and central plus signs. Two narrow marks touch at y=515.
    marks={'WT':[(328,335,548,4),(320,333,532,2),(320,333,524,2),(320,333,518,2),(328,335,512,2)],
           'SCA3':[(414,421,529,4),(404,418,513,4),(404,418,491,4),(404,418,456,4),(414,421,404,4)]}
    q={g:np.array([center(*m) for m in l]) for g,l in marks.items()}
    return ticks,scale,q
if __name__=='__main__':
    path=Path('results/public/dmm1/original.jpeg')
    ticks,s,q=extract(path)
    print(ticks,s)
    with Path(sys.argv[1]).open('x') as f:
        w=csv.writer(f)
        w.writerow(['group','p','pixel','visual','halfwidth3px','print_mean','mean_pixel_read_manually'])
        for g,v in q.items():
            print(g,v,np.polyval(s,v),np.polyval(s,PRINT[g][-1]))
            for p,y in zip(LEVELS,v):
                w.writerow([g,p,y,np.polyval(s,y),-3*s[0],PRINT[g][2],PRINT[g][-1]])
