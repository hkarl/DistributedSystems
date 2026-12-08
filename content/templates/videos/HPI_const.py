from manim import *
from manimpango import register_font, list_fonts
from pathlib import Path

HPIYELLOW = ManimColor((246,168,0))
HPIORANGE = ManimColor((221,97,8))
HPIRED = ManimColor((177,6,58))
HPIGRAY = ManimColor((90,96,101))
HPIBLUE = ManimColor((0,122,158))
HPITEAL = ManimColor((0,127,111))
HPIGREEN = ManimColor((119,154,11))
HPILILAC = ManimColor((118,100,160))

HPIBLACK = ManimColor.from_hex("#212427")
HPILIGHTBLUE = ManimColor.from_hex("#00a4c5")
HPILIGHTTEAL = ManimColor.from_hex("#00ccb2")
HPISALMON = ManimColor.from_hex("#c15b5e")
HPILIGHTRED = ManimColor.from_hex("#ed084e")
HPILIGHTORANGE = ManimColor.from_hex("#f77d26")
HPI_Font = 'Neo Sans'

font_path = Path(__file__).parent.parent.parent / "hpi-slides" / "src" / "NeoSans.ttf"
register_fonts_worked = register_font(str(font_path))
#register_fonts_worked = register_font(r"../../hpi-slides/src/NeoSans.ttf") # has to also be installed on the system
if not register_fonts_worked:
    print("Warning: Could not register HPI font. Make sure it's installed on your system.") 
# print("registering: ", register_fonts_worked)
# fonts = list_fonts()
# print("available fonts: ", fonts)


# make sure LaTeX is in the python path
import sys, subprocess
status = subprocess.getstatusoutput("pdflatex --version")
print(status)
if status[0] != 0:
    sys.path.append("/Library/TeX/texbin/")

    # try again:
    status = subprocess.getstatusoutput("pdflatex --version")
    print(status)
    if status[0] != 0:
        print("Still don't know where to find pdflatex")
    
