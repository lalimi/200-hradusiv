#!/bin/sh
# Архів одним файлом: лише плагін, без історії й без обкладинки репозиторію. Його приймає Claude: Customize → Plugins → Add → Upload plugin.
set -e; cd "$(dirname "$0")/.."; V=$(sed -n 's/.*"version": "\(.*\)".*/\1/p' plugins/200-hradusiv/.claude-plugin/plugin.json); O="${1:-.}/200-hradusiv-$V.zip"
rm -f "$O"; git archive --format=zip --prefix=200-hradusiv/ -o "$O" HEAD:plugins/200-hradusiv; echo "$O"
