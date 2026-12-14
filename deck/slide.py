"""The three things every slide in this deck is made of: a blank slide, a text box and
the rule under a heading. Shared so the chart slides and the summary table are measured
and lettered the same way, and so neither has to import the other."""

from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

RULE = (0.20, 0.82, 12.9, 0.03)
RULE_COLOUR = RGBColor(0x7F, 0x7F, 0x7F)


def blank_slide(presentation):
    # layout 6 is Blank in the default template: no placeholders to work around
    return presentation.slides.add_slide(presentation.slide_layouts[6])


def add_text(slide, box, text, size, bold=False):
    left, top, width, height = box
    shape = slide.shapes.add_textbox(Inches(left), Inches(top),
                                     Inches(width), Inches(height))
    frame = shape.text_frame
    frame.word_wrap = True
    run = frame.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    return shape


def add_rule(slide):
    left, top, width, height = RULE
    shape = slide.shapes.add_shape(1, Inches(left), Inches(top),
                                   Inches(width), Inches(height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = RULE_COLOUR
    shape.line.fill.background()
    shape.shadow.inherit = False
