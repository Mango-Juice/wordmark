# Drawing from outlines

Set SKILL_DIR to the installed skill directory and FONT to an ordinary local TTF/OTF face you have permission to use for your intended output. Run the commands in a new project output directory. By default choose an installed face with a verified SIL Open Font License, such as IBM Plex. Record its source and license for a published example. Honor a requested typeface when its terms cover the intended use, then inspect its outlines. Record the word, font face and edit in the SVG or accompanying handoff so it can be redrawn. Outlined text remains editable as shapes.

```sh
python3 "$SKILL_DIR/scripts/wordmark.py" outline 'Fold' --font "$FONT" --out base.svg
cp base.svg candidate.svg
# Edit only the intended glyph group(s) and spacing in candidate.svg.
python3 "$SKILL_DIR/scripts/wordmark.py" render candidate.svg --out candidate.png --width 1200
```

Inspect the generated groups and their transforms before adding geometry. Glyph coordinates use font units and increase upward inside the drawing group. The helper disables standard and contextual ligatures. Check data-char and data-cluster before targeting repeated letters. Keep counters open after any change. Use an actual hole or mask for negative space that must stay transparent. Use the refit subcommand on the edited SVG if the gesture moves outside the original mark. Confirm the output by opening the raster.

Use Python 3.10 or later and install fontTools and Pillow in a project virtual environment. The compare subcommand needs Pillow 10.1 or later. Provide the HarfBuzz command **hb-shape** on PATH, plus either **rsvg-convert**, macOS **sips**, or the CairoSVG Python package and its native Cairo library. The installer copies the skill; native tools, fonts and Python packages are separate prerequisites. No font is bundled. Use the subcommand help for exact flags. The rendering helper handles self-contained SVGs produced in this workflow.
