PDFS ?= $(wildcard documents/*.pdf)
OUTPUT_DIR := outputs

MARKDOWNS := $(patsubst documents/%.pdf,$(OUTPUT_DIR)/%,$(PDFS))

.PHONY: all extract clean

all: extract
	@echo "All tasks completed successfully."

$(OUTPUT_DIR)/%: documents/%.pdf
	marker_single --output_dir $(OUTPUT_DIR) --output_format markdown $<
	@echo "Extraction complete. JSON and Markdown files created for $<"

extract: $(MARKDOWNS)


clean:
	rm -rf $(OUTPUT_DIR)
	@echo "Cleaned up generated files."