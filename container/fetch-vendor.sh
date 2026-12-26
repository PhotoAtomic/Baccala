#!/bin/sh
# Download and verify everything the runtime image needs into vendor/ (run from the repository root).
# Every file is pinned by sha256: a mismatch stops the build.
set -eu
mkdir -p vendor/dl vendor/x vendor/stage
get() {  # url file sha256
  [ -f "vendor/dl/$2" ] || curl -fL --retry 3 -o "vendor/dl/$2" "$1"
  echo "$3  vendor/dl/$2" | sha256sum -c -
}
get https://github.com/official-stockfish/Stockfish/releases/download/sf_19/stockfish-linux-x86-64-universal.tar.gz stockfish.tar.gz 9defc0d4e55d49c65a6d042f3e571a39fcea499ade6dbe741b53b8c65e03611f
get https://github.com/Disservin/fastchess/releases/download/v1.8.3-alpha/fastchess-linux-x86-64.tar fastchess.tar 7ab4879eda78de88f210d87c04c65f9ea274d20e18d4f1745c6a3ddd8ef35d7e
get https://github.com/official-stockfish/books/raw/master/8moves_v3.pgn.zip 8moves_v3.pgn.zip 7e1e9dd118b4bb97d8a8b5b8a790c86e21f8509d59a27d2883767d94477be02e
tar xzf vendor/dl/stockfish.tar.gz -C vendor/x
tar xf vendor/dl/fastchess.tar -C vendor/x
(cd vendor/x && unzip -o -q ../dl/8moves_v3.pgn.zip)
cp vendor/x/stockfish/stockfish-linux-x86-64-universal vendor/stage/stockfish
cp vendor/x/stockfish/Copying.txt vendor/stage/STOCKFISH-COPYING.txt
cp vendor/x/fastchess-linux-x86-64/fastchess vendor/stage/fastchess
cp vendor/x/fastchess-linux-x86-64/LICENSE vendor/stage/FASTCHESS-LICENSE
cp vendor/x/8moves_v3.pgn vendor/stage/8moves_v3.pgn
echo "0f83d24cc46d2c66c60f16001af5444873bc112b7d028594513426894c12da19  vendor/stage/stockfish" | sha256sum -c -
# Pasteque 0.0.0 (GPL-3.0), built from source in the image
if [ ! -d vendor/pasteque-src/src ]; then
  git clone --quiet https://github.com/vshcherbyna/pasteque vendor/pasteque-src/src
  git -C vendor/pasteque-src/src checkout --quiet e152a29274ba456b6dbb42474ac14e50185191a6
  git -C vendor/pasteque-src/src submodule update --quiet --init
fi
test "$(git -C vendor/pasteque-src/src rev-parse HEAD)" = e152a29274ba456b6dbb42474ac14e50185191a6
echo "vendor/ ready"
