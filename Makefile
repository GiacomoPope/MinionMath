# minionmath: install into your personal TeX tree (TEXMFHOME).
#
#   make install     symlink minionmath.sty into TEXMFHOME, so edits in
#                    this repository take effect everywhere immediately
#   make install-copy  copy instead of symlink (a frozen snapshot)
#   make uninstall   remove it again
#   make specimen    build examples/specimen.pdf and examples/millennium.pdf
#   make example     rebuild example.png, the image in the README
#
# Works on macOS and Linux with TeX Live or MacTeX. No sudo needed.
# Fonts are not touched: install Minion Pro as a normal system font.

TEXMFHOME := $(shell kpsewhich -var-value TEXMFHOME)
DEST      := $(TEXMFHOME)/tex/latex/minionmath
SRC       := $(CURDIR)/minionmath.sty

.PHONY: install install-copy uninstall specimen example check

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
LUALATEX := cd examples && TEXINPUTS=..: lualatex -interaction=nonstopmode

specimen:
	$(LUALATEX) specimen.tex
	$(LUALATEX) specimen.tex
	$(LUALATEX) millennium.tex
	$(LUALATEX) millennium.tex

example:
	$(LUALATEX) example.tex
	pdftoppm -scale-to-x 1350 -scale-to-y -1 -gray -png -singlefile examples/example.pdf example
