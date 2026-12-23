# CLAUDE.md

部品ごとの小さなシミュレータを波でつないで電子回路を動かす、FPGA リアルタイム回路エミュレータ。
いまあるのは、方式を確かめるための Python の参照モデルと、2 ピンの部品の回路 (電圧源・R・C・L・ダイオード) の Verilog。
Verilog は、参照モデルのうちの整数のモデルと 1 ビットも違わないことを合格の条件にする。
実機 (Tang Nano 20K) で実時間に動かし、JTAG で確かめる仕組みは `hwtest/` にある (線形の 7 回路とダイオードの 4 回路は実機で一致した。docs/12)。
実機に書く回路は LED0 を点滅させ、動いていることを目で分かるようにする。

**公開リポジトリ**。機密情報・他の private プロジェクトの名前・個人的な判断の経緯は書かない
(それらは親の非公開ワークスペースに置く)。

検証の結果と図は `docs/` のメモにある。
このリポジトリの数字 (テストの許容値など) は、メモの数字と対応する。

## 方式の要点

- 置くものは 2 種類: 部品シミュレータ (2 ピン) とネット (接続点)。どちらも自分につながる線しか見ない
- 部品とネットは電圧と電流を組にした「波」をやり取りする。回路全体を表す行列は置かない
- 1 tick で全部品と全ネットが 1 回ずつ計算する。数〜数十 tick で波が落ち着いたら、
  C と L が状態を進める (これが 1 サンプル)
- SPICE のように回路全体の方程式を解くコード (`wavesim/reference.py`) は、答え合わせ専用。
  FPGA に載せる側の設計に持ち込まない

## ディレクトリ構成

- `wavesim/` — 参照モデル
  - `netlist.py` — 部品とネットリスト、検証に使う回路
  - `float_sim.py` — 採用した構造の浮動小数点モデル (ダイオードとトランジスタを含む)。
    部品の種類ごとの係数 (`PartRule`、`TUNED_PART_RULES`) もここにある
  - `fixed_sim.py` — 同じ構造のビット精度の整数モデル (R・C・L・電源・ダイオード・トランジスタ。ダイオードは表を引く)。
    ネットの計算は、重みを掛けて足す形 (既定) と、基準のピンとの差に重みを掛ける形 (`net_form="difference"`) を選べる
  - `fixed_bjt.py` — 整数モデルのトランジスタ。接合の電圧を持ち越し、1 tick の中でニュートン法を最大 16 回回す。
    指数関数は 2 のべきの表、ステップは仮数 18 ビット、割り算は 1 ステップに 1 回
  - `reference.py` — SPICE 流の計算 (台形則 + 節点方程式 + ニュートン法)。答え合わせ専用
  - `convergence.py` — 必要な tick の数を測る
  - `bjt.py` — NPN トランジスタ (ガンメル・プーンの直流の部分) と 2SC1815-GR の値。3 本のピンの線に対して解く
  - `diode.py` `ltspice.py` `signals.py` — ダイオードの式、LTspice のネットリストの書き出しと波形の読み込み、入力信号
  - `tick_matrix.py` — 1 tick を行列にして、収束の理論を数値で確かめる。調べるためだけに使う
  - `links.py` — 線の抵抗の決め方。部品が自分だけで決める既定の値 (`part_links`) と、輪の無い回路で回路の形から決める値 (`adapted_links`)
  - `measure.py` — 波形から発振の周波数、切り替わる入力電圧、正弦波の振幅と位相を読む
  - `fixture.py` — 仮想 VNA の治具 (R・C・L を直列と並列に組んだ DUT を、同じ抵抗 Z0 の信号源と負荷の間に直列か並列に入れる)、
    S21・S11 の式、正弦波の応答から S21・S11 を読む関数
  - `ac_reference.py` — 線形の回路を周波数領域で解く計算 (複素数の節点方程式)。答え合わせ専用
  - `verilog.py` — ネットリストから回路の Verilog (最上位の `wave_circuit`) を作る。係数とダイオードの表は整数のモデルの物をそのまま使う。
    いま書けるのは電圧源・R・C・L・ダイオードで、トランジスタは断る。1 tick は 1 クロック (ダイオードのある回路は、表を読む分を足して 2 クロック)。
    サンプルの終わりの 1 クロックで C と L の状態をしまう
- `rtl/` — Verilog。`wave_part.v` (2 ピンの部品)・`wave_diode.v` (ダイオード)・`wave_net.v` (ネット) を、`wavesim/verilog.py` が作る回路がつなぐ。
  `wave_tb.v` はテストベンチ。`pnr_wrap.v` と `pnr_wrap.cst` は配置配線して大きさと速さを測るためだけの包み (実機で動かす物ではない)。
  `wave_meter.v` は実機の計測の回路 (サンプルの合図を作り、クロック・遅れ・出力の CRC を数え、LED0 を点滅させる。docs/12)、
  `wave_noise.v` (擬似乱数) と `wave_am.v` (ゲルマラジオに入れる AM の波) はその入力を作る。
  `meter_tb.v` はそのテストベンチ、`meter.cst` は実機のピン。
  `wave_serial.v` は PC と音をやり取りする回路 (ボードの USB シリアルで受けた塊を回路に通し、PC に返すか I2S のアンプへ出す。回路の手前のゲインも、塊の合間の命令で変わる)、
  `serial_uart.v` はその UART (2 Mbps)、`wave_thru.v` は回路の代わりに入れる素通し、`serial_tb.v` はテストベンチ、`serial.cst` はピン
- `hwtest/` — 実機 (またはシミュレーション) で計測して合否を決める。`design.py` が載せる回路と最上位の Verilog、`source.py` が入力の列 (Python と Verilog の両方)、`expect.py` が整数のモデルの期待値、
  `meter.py` が JTAG の読み書きと判定、`run.py` が入口。JTAG の口と、ビルド・書き込みの道具は、別の公開リポジトリ
  [tommie-circuit-workbook](https://github.com/tommie-jp/tommie-circuit-workbook) の作業ツリーから呼ぶ (写さない)。場所は環境変数 `TOMMIE_CIRCUIT_WORKBOOK`
  USB シリアルで音を通す方は `audio.py` が入口。`circuits.py` が通す回路の一覧 (出力・入力の大きさ・スピーカーの音量)、
  `frame.py` が PC との通信の形、`sounds.py` がテストに使う音、
  `bode.py` が周波数ごとの利得と位相の測定と図 (graph フェンス)、`serial_board.py` が実機、`serial_sim.py` が iverilog。
  I2S の送り手は教科書の物を呼ぶ。出力は `out/audio/`。
  **BL616 は送りと受けを同時に流すと字を落とすので、塊を送ってから返事を待つ** (同時に流さない)
- `tests/` — メモの数字を再現するテスト。`test_rtl.py` は Verilog を iverilog で回して整数のモデルと比べる
  (iverilog が無ければ飛ばす。CI には入れていないので、CI では飛ぶ)。`test_meter.py` の半分はシミュレーションで、教科書の作業ツリーも要る
- `experiments/` — メモの表を出力するスクリプト
- `spice/` — LTspice に与えたネットリスト。`vna-*.cir` は `experiments.ltspice_decks` が書く (手で直さない。テストが突き合わせる)。
  LTspice で回して `data/ltspice/` に波形を書く手順は `experiments/ltspice_export.py` (LTspice の MCP サーバーの上で動かす)
- `data/ltspice/` — LTspice が出した波形 (CSV)。テストはこれと比べるので、LTspice が無くても回る
- `docs/` — 検討メモ (`NN-タイトル.md`)。英語版は `NN-英語の題.en.md`
  - `docs/out/` — メモの回路図とグラフを描いた SVG。GitHub で図を見せるためにコミットする
  - `docs/images/` — リポジトリのサムネ (GitHub の Social preview と README の頭の絵)。
    `gen_social_preview.py` が英語と日本語の SVG と PNG を書く (headless Chrome で焼く)。
    収束の曲線は README の図4 と同じ値なので、図4 を直したらこちらも直す
- `scripts/figures.py` — `docs/` のフェンス (回路図・グラフ・オシロスコープの画面・PlantUML の図) を SVG に描き、フェンスの 1 行目に名札のコメント、フェンスの直後に画像の行を書く。
  PlantUML の図は `plantuml` コマンドが要る
- `.github/workflows/ci.yml` — テストと ruff (Python 3.11 と 3.12)。テストはコアの数だけ並列に回す。
  Markdown と図 (`docs/out/`・`docs/images/`) だけを直したときは回らない (テストが読むのは `docs/` の CSV だけ)。図は描き直さない
- `.github/workflows/markdown.yml` — Markdown の lint。どの変更でも回る
- `LICENSE` — MIT
- `package.json` — 図を描く道具 (tommie-fence の circuit-fence・graph-fence・scope-fence)。`npm install` で入れる

## 動かし方

```bash
python3 -m venv .venv
.venv/bin/pip install numpy pytest pytest-xdist
.venv/bin/python -m pytest                        # 964 件、約 230 秒 (3 割は中波 AM ラジオ)
.venv/bin/python -m pytest -n auto --dist worksteal  # 並列に回す。4 コアで約 60 秒 (CI と同じ)
uvx ruff check . && uvx ruff format --check .      # lint と整形 (設定は pyproject.toml)
.venv/bin/python -m experiments.compare_ltspice   # LTspice との比較
.venv/bin/python -m experiments.rtl_resources     # Verilog を合成して掛け算器の数と最高周波数を出す (yosys と nextpnr が要る)
.venv/bin/python -m hwtest.run bridge             # 実機で計測する (SRAM に書く)。--sim はボード無し、--broken coef は不合格になるのが正しい
.venv/bin/python -m hwtest.audio check            # テストの音を実機との間で往復させる (pyserial が要る。--sim はボード無し)
.venv/bin/python -m hwtest.audio check --circuit lc-low-pass-1k  # 回路を載せて、整数のモデルと 1 ビットも違わないことを見る (--rate 46875 は鳴らすときの速さ)
.venv/bin/python -m hwtest.audio play sweep --circuit lc-low-pass-1k --verify  # 突き合わせてからスピーカーで鳴らす (音のファイルも指せる。--volume-db で音量、既定は -24)
.venv/bin/python -m hwtest.audio voice            # マイクで録音し (ビープの後に 8 秒)、素通しとローパスの順で鳴らす
.venv/bin/python -m hwtest.audio demo             # 全部の回路を、素通し → 回路の順に鳴らす (--circuit で 1 つだけ)
.venv/bin/python -m hwtest.audio knob             # クリッパを鳴らしながら、打ち込んだ数字でゲインを変える (実機では未検証)
.venv/bin/python -m hwtest.audio bode --circuit lc-low-pass-1k  # 整数のモデルでボード線図 (--board で実機を測る)
.venv/bin/python -m experiments.finer_steps       # 刻みを細かくした参照の計算と LTspice の差
.venv/bin/python -m experiments.ltspice_decks     # 仮想 VNA の代表の回路の LTspice のネットリストを spice/ に書く
.venv/bin/python -m experiments.diode_table       # ダイオードの式を表に置き換えたときの出力の変わり方
.venv/bin/python -m experiments.diode_links       # ダイオードの線の抵抗の決め方と、波の大きさ・tick の数
.venv/bin/python -m experiments.coefficient_bits  # ネットの係数と語のビット数、差で持つ形の効き (約 3 分)
.venv/bin/python -m experiments.fixture_response  # docs/13 のグラフの ○ の値 (docs/13-response-*.csv) を書く
.venv/bin/python -m experiments.crystal_radio_scope  # docs/13 のオシロの図の波形 (docs/13-crystal-radio*.csv) を書く
.venv/bin/python -m experiments.crystal_radio_graphs # docs/13 のゲルマラジオのスペクトルと特性の値を書く (約 1 分)
.venv/bin/python -m experiments.crystal_radio_ticks  # ゲルマラジオに要る tick の数と語の幅 (約 30 秒)
.venv/bin/python -m experiments.transistor_graphs  # docs/13 のトランジスタ 1 個の入出力のグラフの値を書く
.venv/bin/python -m experiments.transistor_iv      # docs/13 のトランジスタの特性 (出力特性・ガンメル・プロット・電流増幅率) の値と LTspice のデッキを書く
.venv/bin/python -m experiments.common_emitter_ticks  # エミッタ接地で tick が多く要る原因 (約 1 分)
.venv/bin/python -m experiments.fixed_transistor  # 整数のトランジスタと浮動小数点のモデル・参照の計算の差 (約 3 分)
.venv/bin/python -m experiments.tick_count        # 必要な tick の数
.venv/bin/python -m experiments.fixed_point       # 固定小数点の精度
.venv/bin/python -m experiments.convergence_theory  # 収束の理論を数値で確かめる
.venv/bin/python -m experiments.link_resistance     # 線の抵抗の決め方と tick の数
.venv/bin/python -m experiments.feedback_circuits   # 正帰還の回路 (約 10 分)
.venv/bin/python -m experiments.memo_figures       # docs/07 のグラフの数字 (CSV と点列) を出す
.venv/bin/python -m experiments.audio_figures waves  # docs/14 の波形の CSV (bode を指すと、実機で周波数特性を測る)
.venv/bin/python -m experiments.part_rules         # 部品ごとの係数と tick の数 (約 15 分)

npm install                                       # 図を描く道具を入れる (最初の 1 回)
.venv/bin/python -m scripts.figures               # docs/ の図を描き直し、画像の行と名札を書き直す
.venv/bin/python -m scripts.figures --check       # 画像の行か名札が古ければ 1 で終わる
```

## 運用ルール

1. **公開/非公開の境界を守る**: 他の private プロジェクト名、個人的な判断の経緯は書かない。
   書くときは文脈を外しても意味が通る形にする
2. **マージは fast-forward のみ**: 作業ブランチを切ってコミットし、`git merge --ff-only` で main に取り込む
3. **コミットは conventional commits 形式** (`feat:` / `fix:` / `docs:` / `chore:` など)
4. **Markdown は lint を通す**: `npx markdownlint-cli 'CLAUDE.md' 'README.md' 'README.ja.md' 'docs/*.md'`
5. **`docs/` の回路図・グラフ・オシロスコープの画面のフェンスを足す・直したら `scripts.figures` を回す**: GitHub はフェンスを図にしないので、
   フェンスの直後に同じ図の SVG (`docs/out/`) への画像の行を置いている。
   フェンスの 1 行目 (`title:` の前) には何の図かを示す名札のコメント
   (`# 回路図 (tommie-fence の circuit フェンス)`、`*.en.md` では `# Schematic (tommie-fence circuit fence)`) を置く。
   画像の行と名札はスクリプトが書くので、手で書かない・消さない。
   VS Code のプレビューでは、tommie-fence の拡張がこの画像を畳む
6. **README は英語 (`README.md`) と日本語 (`README.ja.md`) の 2 本**: 片方を直したら、もう片方も直す。
   README の図の元は `docs/00-readme-figures.en.md` (英語) と `docs/00-READMEの図.md` (日本語) に置き、README には描いた SVG だけを載せる
7. **参照モデルを変えたらテストを回す**: 数字が変わったら、`docs/` のメモとどちらが正しいかを確かめてから直す
8. **メモの英語版 (`docs/NN-英語の題.en.md`) は日本語版の訳**: 日本語版が原本。日本語版を直したら英語版も同じに直す。
   フェンスの中は日本語版と数を 1 つも変えない (題・軸・凡例・注記の字だけを訳す)。
   名札・画像の行・図はスクリプトが英語で書く。英語の README は英語版を指す
