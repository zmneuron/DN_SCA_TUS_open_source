from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import MaxNLocator

COLORS={'M0':'#596974','MR':'#c56a31','MP':'#167a75'}
BLUE='#365e98'
DARK='#152d36'
def setup():
    folder=Path('/usr/share/fonts/google-noto-cjk')
    files=list(folder.glob('NotoSansCJKsc-Regular.otf'))+list(folder.glob('NotoSansCJKsc-Bold.otf'))
    for font in files:
        font_manager.fontManager.addfont(str(font))
    name=font_manager.FontProperties(fname=files[0]).get_name() if files else 'Noto Sans CJK SC'
    plt.rcParams['font.family']=name
    plt.rcParams.update({'axes.spines.top':False,'axes.spines.right':False,'axes.labelcolor':DARK,
       'axes.titlecolor':DARK,'axes.titlesize':12,'figure.dpi':110,'savefig.dpi':155,
       'axes.unicode_minus':False,'font.size':10,'legend.frameon':False})
def save(fig,p):
    fig.savefig(p,bbox_inches='tight',facecolor='white',pad_inches=.2)
    plt.close(fig)
