# SIM など先行研究との関係

このプロジェクトの方式 (部品とネットが波をやり取りし、tick を繰り返して落ち着かせる) が、
既存のどの方式に近いかを調べた記録。方式の呼び方を決めるための材料にする。調べたのは 2026-12-10。

## 結論

- **「SIM」とは呼ばない。** Scattering Iterative Method (SIM) は考え方が最も近いが、回路全体の散乱行列を必ず使う。
  このプロジェクトは行列を置かず、ネットごとの接続点と tick の反復で置き換えている。
- **断りなしに「WDF」とも呼ばない。** 教科書の WDF は、反射が出ないように合わせたポートとアダプタの木で、反復せずに計算する。
  「波動デジタル (WD) の原理に基づく」という言い方なら正確。
- **反復の考え方は Schwerdtfeger・Kummert の多次元 WDF に、構造は TLM に近い。**
  関連研究としては「SIM と多次元 WDF の反復の系譜にあり、接合を TLM のように節点ごとに分けた、行列を使わない変種」と書ける。
- **FPGA に載せた SIM は見つからなかった。** 全部品と全ネットを tick ごとに並列に計算する形は、調べた範囲では先行例が無い。

```mermaid
---
title: 図3-1 先行研究との関係 — 4 つの方式からそれぞれ一部を受け継いでいる
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    WDF["教科書の WDF<br>(アダプタの木)"] -->|波と台形則| OURS
    MD["多次元 WDF の反復<br>(Schwerdtfeger・Kummert)"] -->|サンプルの中の反復| OURS
    SIM["SIM<br>(Bernardini・Sarti ら)"] -->|局所の散乱と反復| OURS
    TLM["TLM による回路の計算<br>(Hui・Christopoulos)"] -->|節点ごとの散乱| OURS
    OURS["このプロジェクト<br>行列を使わない変種"]
```

## 調べた方式

比べる相手にしたこのプロジェクトの方式は次のとおり ([wavesim/float_sim.py](../wavesim/float_sim.py))。

- 2 ピンの部品とネットを、ネットリストのままつなぐ。アダプタの木も、回路全体の行列も置かない。
- 部品とネットは電圧波 (`a = v + R·i`、`b = v − R·i`) をやり取りする。C と L は台形則で離散化する。
- ピンごとに線があり、線の抵抗は目安で決める (部品の等価抵抗の 1/2、ダイオードは 500 Ω)。反射は残る。
- ネットは、つながる線の並列の接続点として波を散乱させる。
- 1 tick で全部品と全ネットが 1 回ずつ計算する。数〜数十 tick で落ち着いたら C と L が状態を進める。
  波は次のサンプルへ持ち越す。
- 非線形の部品 (ダイオード) は、自分の式だけを解く。個数の制限は無い。

## SIM の中身

Bernardini・Sarti ら (ミラノ工科大) の方式。原論文 [4] は太陽電池アレイの解析が対象で、動的な回路 (C と L) へは [5] などで広げられた。
以下は、SIM を再記述した [1] と [2] の全文で確かめた。

- **構造**: N 個の 1 ポートの部品を、1 個の N ポートの接合につなぐ。接合は散乱行列 S で表す。
- **S の求め方**: 基本ループ行列 B かカットセット行列 Q から求める。
  `S = 2Qᵀ(QZ⁻¹Qᵀ)⁻¹QZ⁻¹ − I`、または `S = I − 2ZBᵀ(BZBᵀ)⁻¹B`。回路全体のトポロジの行列と逆行列が要る。
- **反復**: 1 サンプルの中で次の 2 段を、電圧の変化が閾値を下回るまで繰り返す。
  - 局所の散乱: 線形の部品は `b = Vg`。非線形の部品は各自のスカラの式をニュートン法で解く。
  - 大域の散乱: `a = S·b`。
- **ポートの抵抗**: 線形の部品は `Z = Rg` に合わせて反射をなくす。
  非線形の部品は、前のサンプルの動作点での接線の抵抗に毎サンプル合わせ、S を作り直す。
- **S の更新の重さ**: [1] の実測では、計算時間の 72% が Z と S の更新だった。
- **始め方**: 前のサンプルの波と電圧から始める。
- **反復の回数**: [1] のダイオードクリッパ (ダイオード 5 個) で 1 サンプルに平均 1.5 回。[2] では Z を更新すると 7 回、固定だと 37 回。
- **収束**: 十分条件は `srad(S·Jf) < 1`。接続網が無損失で相反、Z がすべて正、各部品の電圧と電流の関係が単調増加なら成り立つ
  ([2] が [4] と [8] を引いて書いている)。
- **並列**: [1] は非線形の部品を別のスレッドで並列に解けると述べる。
  HSIM [6] は接合を木に分け、[7] はマルチコア CPU で並列化した。

## このプロジェクトとの比較

```mermaid
---
title: 図3-2 SIM は全部を 1 つの接合 (行列 S) につなぎ、このプロジェクトはネットごとに分ける
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    subgraph SIMG["SIM"]
        direction TB
        P1["部品"] <--> S["N ポートの接合<br>散乱行列 S"]
        P2["部品"] <--> S
        P3["部品"] <--> S
        P4["部品"] <--> S
    end
    subgraph OURSG["このプロジェクト"]
        direction TB
        Q1["部品"] <--> NA(("ネット A"))
        Q2["部品"] <--> NA
        Q2 <--> NB(("ネット B"))
        Q3["部品"] <--> NB
        Q4["部品"] <--> NB
    end
    SIMG ~~~ OURSG
```

| 項目 | SIM | このプロジェクト |
| --- | --- | --- |
| 波の定義 | 電圧波 | 同じ |
| C と L | 台形則などの等価回路 | 台形則 (同じ) |
| サンプルの中の反復 | あり | あり (同じ) |
| 始め方 | 前のサンプルの値から | 同じ |
| 非線形の部品 | 各自が自分の式だけを解く。個数の制限なし | 同じ |
| 線形の回路網 | 回路全体の行列 S (逆行列あり) | ネットごとの接続点だけ。行列なし |
| ポートの抵抗 | 線形は反射が出ないよう合わせ、非線形は毎サンプル更新 | 目安で固定。反射が残る |
| 波の単位 | 1 ポートに波 1 組 | ピンごとに線 |
| 並列の単位 | 非線形の部品をスレッドごと | 全部品と全ネットを tick ごと |

次の 2 点は推論で、文献では確かめていない。

- 線形の回路なら、SIM は 1 回で解ける (合わせた部品は `b = Vg` で、届いた波に依らないため)。
  このプロジェクトは線形の回路でも 8〜32 tick かかる。SIM が S の逆行列で直接解く所を、接続点の間の緩和で解いているから。
- SIM の収束の証明は、1 個の接合と合わせたポートを前提にしている。このプロジェクトにそのままは当てはまらない。

## ほかの近い先行研究

| 方式 | 近い所 | 違う所 | 確かめ方 |
| --- | --- | --- | --- |
| 多次元 WDF の反復 (Schwerdtfeger・Kummert) [3] | 合わせていないポートに反復方向の遅延を入れ、サンプルの中で繰り返す。状態は反復の間そのまま保つ。前のサンプルから始める。ポートの抵抗は自由な値で、おおよそ合わせるよう勧めている | アダプタによる WDF の構造は残す | 全文 |
| TLM による回路シミュレーション (Hui・Christopoulos・Fung) [9] [10] | C と L を伝送線で表し、節点で波を散乱させる。リンクで回路を切り離して並列に計算する | リンクの遅延は 1 刻みぶんの物理的な遅延。落ち着くまでの反復はしない | 抄録 |
| デジタルウェーブガイド網 (Smith・Rocchesso) [11] | N 本が集まる並列の接合の式が、ネットの式と同じ | 枝は遅延線 | 抄録 |
| 最適化波形緩和 (Gander・Ruehli) [12] | 部分回路の間で電圧と電流の組 (波にあたる) をやり取りする。係数を最適化して収束を速める | 波形全体を単位に反復する | 抄録 |
| LIM (Schutt-Ainé) [13] | 行列を使わず、局所の更新だけで進める | 波も反復も使わない | 抄録 |
| FPGA の WDF エミュレータ (Alshaya ら) [14] | SPICE のネットリストから FPGA まで | 木構造の WDF (32 クロックで 1 サンプル)。局所の反復ではない | 抄録 |
| まとめて解くニュートン法 (Olsen・Werner・Smith) [15] | 非線形の部品が複数ある WDF | 非線形の部品を 1 つにまとめ、多次元のニュートン法で解く。逆の方向 | [1] の記述 |

- [3] は、損失のある構造なら反復が縮小写像になることを示している。このプロジェクトの収束を説明する手がかりになる。
- [12] の係数の最適化は、線の抵抗 (いまは等価抵抗の 1/2) の決め方の手がかりになる。

## 呼び方の案

| | 案 |
| --- | --- |
| 日本語 | ネット単位の散乱による波動緩和法 |
| 日本語 (説明の形) | 波動デジタル (WD) の原理に基づく、行列を使わない反復法 |
| 英語 | matrix-free, netlist-topology wave relaxation |
| 英語 | node-wise scattering relaxation in the wave digital domain |
| 英語 | locally-scattered wave digital fixed-point iteration |

名前はまだ決めていない。「波形緩和 (waveform relaxation)」は別の方式の名前なので、「波動緩和」と書くなら最初に定義を添える。

## 確かめられた範囲

- **全文で確かめた**: [1] [2] [3]。SIM の中身の記述は [1] と [2] に基づく。
- **全文を読めなかった**: [4] [5] [6] [7] [8]。配布元が取得を拒んだ。収束の定理の正確な文言は未確認。
- **抄録か書誌だけ**: [9]〜[14]。
- 公開する文書で SIM との関係を書く前に、原論文 [4] を手で取って、収束の条件と S の定義を確かめる。

## 参考リンク

1. [Proverbio・Bernardini・Sarti、EUSIPCO 2020](https://www.eurasip.org/Proceedings/Eusipco/Eusipco2020/pdfs/0000151.pdf) — SIM の再記述と、S の更新を減らす工夫
2. [Massi・Manino・Bernardini、DAFx24](https://pure.manchester.ac.uk/ws/portalfiles/portal/338508294/main_v5_camera_ready.pdf) — SIM の再記述と収束の条件
3. [Schwerdtfeger・Kummert、EUSIPCO 2014](https://new.eurasip.org/Proceedings/Eusipco/Eusipco2014/HTML/papers/1569923213.pdf) — 多次元 WDF による反復
4. [Bernardini・Maffezzoni・Daniel・Sarti、IEEE TCAS-I 65 巻 4 号 (2018 年)](https://re.public.polimi.it/handle/11311/1061617) — SIM の原論文。DOI 10.1109/TCSI.2017.2756917
5. [Bernardini・Maffezzoni・Sarti、IEEE/ACM TASLP 27 巻 11 号 (2019 年)](https://re.public.polimi.it/bitstream/11311/1121139/1/Bernardini_LMSDMs_VA_2019_Iris.pdf) — 動的な回路への拡張
6. [Giampiccolo ら、Int. J. Circuit Theory Appl. (2022 年)](https://onlinelibrary.wiley.com/doi/full/10.1002/cta.3146) — HSIM
7. [Giampiccolo・Natoli・Bernardini・Sarti、JAES 70 巻 6 号 (2022 年)](https://re.public.polimi.it/handle/11311/1217627) — HSIM の並列化
8. Albertini・Bernardini・Sarti、AES 150th Convention (2021 年) — 収束の解析。[2] の参考文献として確認。URL は未取得
9. [Hui・Christopoulos、Proc. IEE A 139 巻 6 号 (1992 年)](https://repository.hku.hk/handle/10722/136928) — TLM による回路シミュレーション
10. [Fung・Hui、スタブとリンクの変換](https://typeset.io/pdf/norton-tlm-based-stub-link-conversion-technique-3jiq6oxc68.pdf) と [並列化](https://www.witpress.com/elibrary/wit-transactions-on-engineering-sciences/3/13250)
11. [Smith・Rocchesso、デジタルウェーブガイド網の接合](https://ccrma.stanford.edu/~jos/wgj/)
12. [Gander・Ruehli、最適化波形緩和](https://research.ibm.com/publications/optimized-waveform-relaxation-methods-for-rc-type-circuits) と [Al-Khaleel らの続き](https://arxiv.org/abs/2001.04949)
13. [Schutt-Ainé、LIM](https://experts.illinois.edu/en/publications/latency-insertion-method-lim-for-the-fast-transient-simulation-of/)
14. [Alshaya ら、ISCAS 2016](https://ieeexplore.ieee.org/document/7527483) — FPGA の WDF エミュレータ
15. [Olsen・Werner・Smith、DAFx16](https://www.dafx.de/paper-archive/2016/dafxpapers/39-DAFx-16_paper_14-PN.pdf) — 複数の非線形をまとめて解く
