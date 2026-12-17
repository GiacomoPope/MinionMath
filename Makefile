# minionmath: install into your personal TeX tree (TEXMFHOME).
#
#   make install     symlink minionmath.sty into TEXMFHOME, so edits in
#                    this repository take effect everywhere immediately
#   make install-copy  copy instead of symlink (a frozen snapshot)
#   make uninstall   remove it again
#   make specimen    build examples/specimen.pdf and examples/millennium.pdf
#   make example     build examples/example.pdf and example.png, the image
#                    in the README
#   make compare     build compare-default.png and compare-local.png, the
#                    README's comparison of the two maths set-ups (needs
#                    make mathfont-install first)
#                    (add MATHFONT=local to either to use the locally built
#                    maths font: make specimen MATHFONT=local)
#   make mathfont    build build/MinionProMath-{Regular,Bold}.otf from your
#                    own Minion Pro (personal use only, never distribute them)
#   make mathfont-install   ... and install them into your fonts folder,
#                    for  \usepackage[mathfont=local]{minionmath}
#
# Works on macOS and Linux with TeX Live or MacTeX. No sudo needed.
# Fonts are not touched: install Minion Pro as a normal system font.

TEXMFHOME := $(shell kpsewhich -var-value TEXMFHOME)
DEST      := $(TEXMFHOME)/tex/latex/minionmath
SRC       := $(CURDIR)/minionmath.sty

.PHONY: install install-copy uninstall specimen example compare mathfont mathfont-install check

install:
	@mkdir -p "$(DEST)"
	@ln -sfn "$(SRC)" "$(DEST)/minionmath.sty"
	@echo "Linked $(DEST)/minionmath.sty -> $(SRC)"
	@$(MAKE) --no-print-directory check

install-copy:
	@mkdir -p "$(DEST)"
	@rm -f "$(DEST)/minionmath.sty"
	@cp "$(SRC)" "$(DEST)/minionmath.sty"
	@echo "Copied minionmath.sty to $(DEST)"
	@$(MAKE) --no-print-directory check

uninstall:
	@rm -rf "$(DEST)"
	@echo "Removed $(DEST)"

check:
	@cd / && printf 'TeX now finds: %s\n' "$$(kpsewhich minionmath.sty)"

# The examples use this repository's minionmath.sty, installed or not.
# The PDFs are not kept in the repository: build them here.
LUALATEX := cd examples && TEXINPUTS=..: lualatex -interaction=nonstopmode
MATHFONT :=
tex = $(LUALATEX) -jobname=$(1) '$(if $(MATHFONT),\PassOptionsToPackage{mathfont=$(MATHFONT)}{minionmath})\input{$(1)}'

specimen:
	$(call tex,specimen)
	$(call tex,specimen)
	$(call tex,millennium)
	$(call tex,millennium)

example:
	$(call tex,example)
	pdftoppm -scale-to-x 1350 -scale-to-y -1 -gray -png -singlefile examples/example.pdf example

compare:
	$(MAKE) --no-print-directory compare-one MATHFONT=default
	$(MAKE) --no-print-directory compare-one MATHFONT=local

compare-one:
	$(call tex,compare)
	pdftoppm -scale-to-x 1350 -scale-to-y -1 -gray -png -singlefile examples/compare.pdf compare-$(MATHFONT)

# The maths font builder runs in a private Python environment (fontTools).
VENV := tools/.venv
$(VENV)/bin/python:
	python3 -m venv $(VENV)
	PIP_USER=0 $(VENV)/bin/pip install --quiet --no-user fonttools

mathfont: $(VENV)/bin/python
	$(VENV)/bin/python tools/build-mathfont.py

mathfont-install: $(VENV)/bin/python
	$(VENV)/bin/python tools/build-mathfont.py --install
