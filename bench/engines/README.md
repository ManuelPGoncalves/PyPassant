# Calibration engines

`bench/calibrate.py` rates PyPassant against opponents of known strength. They are
built or downloaded here and are not committed (see `.gitignore`).

**Stockfish** (GPL-3.0), played with `UCI_LimitStrength` at fixed `UCI_Elo` levels:

```bash
cd bench/engines
git clone --depth 1 --branch sf_19 https://github.com/official-stockfish/Stockfish.git stockfish-src
make -C stockfish-src/src -j4 build ARCH=apple-silicon   # or x86-64-avx2, see `make help`
cp stockfish-src/src/stockfish .
```

**Maia** (GPL-3.0): networks trained to imitate Lichess players of a given rating,
run by **lc0** with one network evaluation per move (no search):

```bash
cd bench/engines
mkdir -p maia && for r in 1100 1300 1500 1700 1900; do
  curl -fsSL -o maia/maia-$r.pb.gz \
    https://github.com/CSSLab/maia-chess/releases/download/v1.0/maia-$r.pb.gz
done
python3 -m venv buildenv && buildenv/bin/pip install meson ninja
git clone --depth 1 --branch v0.32.1 https://github.com/LeelaChessZero/lc0.git lc0-src
cd lc0-src && PATH="$PWD/../buildenv/bin:$PATH" meson setup build/release \
  --buildtype release -Dblas=true -Daccelerate=true -Dmetal=disabled -Dgtest=false
PATH="$PWD/../buildenv/bin:$PATH" meson compile -C build/release
cp build/release/lc0 ..
```

On Linux, drop `-Daccelerate=true` and install OpenBLAS instead.
Homebrew (`brew install stockfish lc0`) works too where it has bottles for your macOS.
