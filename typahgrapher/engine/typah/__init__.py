"""TypÅHgrapher font engine.

Modules are deliberately independent so the engine can be embedded in a
desktop shell later without the web server:

  svg_import  SVG/ZIP parsing, transform flattening, fill rules, strokes
  naming      filename / group name -> Unicode mapping
  outlines    path helpers on top of skia-pathops
  placement   shared coordinate system, baseline and scale inference
  profiles    horizontal outline profiles used by spacing and kerning
  spacing     sidebearings, advance widths, word space, vertical metrics
  kerning     pair kerning, kerning classes and review flags
  compiler    OTF / TTF / WOFF2 compilation with GPOS kerning
  validate    reopen, sanitize and shape-test compiled fonts
  package     downloadable export package (fonts, CSS, specimen)
  project     project document defaults and the processing pipeline
  demo        original demo alphabet, emitted as real SVG files
"""

__version__ = "0.1.0"
