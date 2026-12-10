# Relation to SIM and other prior work

English translation of [03-SIMなど先行研究との関係.md](03-SIMなど先行研究との関係.md). The Japanese note is the original.

A record of which existing methods this project's method (parts and nets exchange waves, and ticks repeat until the waves settle) is closest to.
It is material for deciding what to call the method. Researched on 2026-12-10.

## Conclusion

- **Do not call it "SIM".** The Scattering Iterative Method (SIM) is the closest in idea, but it always uses a scattering matrix of the whole circuit.
  This project has no matrix and replaces it with a junction per net and repeated ticks.
- **Do not call it "WDF" without a qualifier either.** A textbook WDF is a tree of ports matched so that no reflection occurs and adaptors, computed without iteration.
  "Based on wave digital (WD) principles" is an accurate way to put it.
- **The iteration is close to the multidimensional WDF of Schwerdtfeger and Kummert, and the structure is close to TLM.**
  As related work it can be described as "a matrix-free variant in the lineage of the iterations of SIM and multidimensional WDF, with the junction split per node as in TLM".
- **No SIM on an FPGA was found.** Computing every part and every net in parallel every tick has no precedent, as far as was searched.

```mermaid
---
title: Fig. 3-1 Relation to prior work — part of each of 4 methods is inherited
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    WDF["Textbook WDF<br>(tree of adaptors)"] -->|waves and trapezoidal rule| OURS
    MD["Multidimensional WDF iteration<br>(Schwerdtfeger, Kummert)"] -->|iteration within a sample| OURS
    SIM["SIM<br>(Bernardini, Sarti et al.)"] -->|local scattering and iteration| OURS
    TLM["Circuit computation by TLM<br>(Hui, Christopoulos)"] -->|scattering per node| OURS
    OURS["This project<br>a matrix-free variant"]
```

## Methods examined

The method of this project used for the comparison is as follows ([wavesim/float_sim.py](../wavesim/float_sim.py)).

- Two-pin parts and nets are connected as in the netlist. There is no tree of adaptors and no matrix of the whole circuit.
- Parts and nets exchange voltage waves (`a = v + R·i`, `b = v − R·i`). C and L are discretized by the trapezoidal rule.
- Each pin has a line, and the line resistance is set by a rule of thumb (1/2 of the part's equivalent resistance, 500 Ω for diodes). Reflections remain.
- A net scatters waves as a parallel junction of the lines connected to it.
- In 1 tick, every part and every net computes once. Once the waves settle after a few to a few tens of ticks, C and L advance their state.
  The waves carry over to the next sample.
- A nonlinear part (diode) solves only its own equation. There is no limit on how many there are.

## What SIM is

The method of Bernardini, Sarti et al. (Politecnico di Milano). The original paper [4] deals with the analysis of solar cell arrays; it was extended to dynamic circuits (C and L) in [5] and others.
What follows was checked against the full texts of [1] and [2], which restate SIM.

- **Structure**: N one-port parts are connected to one N-port junction. The junction is represented by a scattering matrix S.
- **How S is obtained**: from the fundamental loop matrix B or the cut-set matrix Q.
  `S = 2Qᵀ(QZ⁻¹Qᵀ)⁻¹QZ⁻¹ − I`, or `S = I − 2ZBᵀ(BZBᵀ)⁻¹B`. It needs the topology matrix of the whole circuit and a matrix inverse.
- **Iteration**: within one sample, the following 2 stages repeat until the change in voltage falls below a threshold.
  - Local scattering: a linear part gives `b = Vg`. Each nonlinear part solves its own scalar equation by Newton's method.
  - Global scattering: `a = S·b`.
- **Port resistance**: a linear part is matched with `Z = Rg`, so it does not reflect.
  A nonlinear part is matched every sample to the tangent resistance at the operating point of the previous sample, and S is rebuilt.
- **Cost of updating S**: in the measurements of [1], 72% of the computing time went into updating Z and S.
- **Starting point**: it starts from the waves and voltages of the previous sample.
- **Number of iterations**: for the diode clipper of [1] (5 diodes), 1.5 per sample on average. In [2], 7 with Z updated, 37 with Z fixed.
- **Convergence**: the sufficient condition is `srad(S·Jf) < 1`. It holds if the connection network is lossless and reciprocal, all Z are positive, and the voltage-current relation of every part is monotonically increasing
  ([2] states this citing [4] and [8]).
- **Parallelism**: [1] notes that nonlinear parts can be solved in parallel in separate threads.
  HSIM [6] splits the junction into a tree, and [7] parallelized it on a multicore CPU.

## Comparison with this project

```mermaid
---
title: Fig. 3-2 SIM connects everything to one junction (matrix S); this project splits it per net
---
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    subgraph SIMG["SIM"]
        direction TB
        P1["Part"] <--> S["N-port junction<br>scattering matrix S"]
        P2["Part"] <--> S
        P3["Part"] <--> S
        P4["Part"] <--> S
    end
    subgraph OURSG["This project"]
        direction TB
        Q1["Part"] <--> NA(("Net A"))
        Q2["Part"] <--> NA
        Q2 <--> NB(("Net B"))
        Q3["Part"] <--> NB
        Q4["Part"] <--> NB
    end
    SIMG ~~~ OURSG
```

| Item | SIM | This project |
| --- | --- | --- |
| Definition of the wave | Voltage wave | Same |
| C and L | Equivalent circuit by the trapezoidal rule or similar | Trapezoidal rule (same) |
| Iteration within a sample | Yes | Yes (same) |
| Starting point | From the values of the previous sample | Same |
| Nonlinear parts | Each solves only its own equation. No limit on how many | Same |
| Linear network | Matrix S of the whole circuit (with a matrix inverse) | Only a junction per net. No matrix |
| Port resistance | Linear parts matched so they do not reflect; nonlinear parts updated every sample | Fixed by a rule of thumb. Reflections remain |
| Unit of waves | One pair of waves per port | A line per pin |
| Unit of parallelism | Nonlinear parts, one per thread | Every part and every net, every tick |

The next 2 points are inferences and have not been checked against the literature.

- For a linear circuit, SIM solves it in 1 pass (a matched part gives `b = Vg`, which does not depend on the incoming wave).
  This project takes 8 to 32 ticks even for a linear circuit, because where SIM solves directly with the inverse of S, this project solves by relaxation between junctions.
- The convergence proof of SIM assumes one junction and matched ports. It does not apply to this project as it stands.

## Other close prior work

| Method | What is close | What differs | How checked |
| --- | --- | --- | --- |
| Multidimensional WDF iteration (Schwerdtfeger, Kummert) [3] | Puts a delay in the iteration direction at unmatched ports and repeats within a sample. The state is held unchanged during the iteration. Starts from the previous sample. The port resistance is free, and roughly matching it is recommended | Keeps the WDF structure built from adaptors | Full text |
| Circuit simulation by TLM (Hui, Christopoulos, Fung) [9] [10] | Represents C and L by transmission lines and scatters waves at nodes. Splits the circuit with links and computes the pieces in parallel | The delay of a link is a physical delay of one time step. No iteration until settling | Abstract |
| Digital waveguide networks (Smith, Rocchesso) [11] | The equation of a parallel junction where N branches meet is the same as the net equation | The branches are delay lines | Abstract |
| Optimized waveform relaxation (Gander, Ruehli) [12] | Exchanges voltage-current pairs (corresponding to waves) between subcircuits. Optimizes coefficients to speed up convergence | Iterates over whole waveforms | Abstract |
| LIM (Schutt-Ainé) [13] | Proceeds by local updates only, with no matrix | Uses neither waves nor iteration | Abstract |
| WDF emulator on an FPGA (Alshaya et al.) [14] | From a SPICE netlist to an FPGA | A tree-structured WDF (1 sample in 32 clocks). Not local iteration | Abstract |
| Newton's method solving everything together (Olsen, Werner, Smith) [15] | A WDF with several nonlinear parts | Groups the nonlinear parts into one and solves with multidimensional Newton's method. The opposite direction | Description in [1] |

- [3] shows that with a lossy structure the iteration is a contraction mapping. This is a clue for explaining the convergence of this project.
- The coefficient optimization of [12] is a clue for how to choose the line resistance (now 1/2 of the equivalent resistance).

## Candidate names

| | Candidate |
| --- | --- |
| Japanese | ネット単位の散乱による波動緩和法 (wave relaxation by per-net scattering) |
| Japanese (descriptive form) | 波動デジタル (WD) の原理に基づく、行列を使わない反復法 (a matrix-free iterative method based on wave digital (WD) principles) |
| English | matrix-free, netlist-topology wave relaxation |
| English | node-wise scattering relaxation in the wave digital domain |
| English | locally-scattered wave digital fixed-point iteration |

No name has been chosen yet. "Waveform relaxation" is the name of a different method, so if "wave relaxation" (波動緩和) is used, a definition should come with its first use.

## What was checked

- **Checked in full text**: [1] [2] [3]. The description of SIM is based on [1] and [2].
- **Full text not readable**: [4] [5] [6] [7] [8]. The distributors refused the download. The exact wording of the convergence theorems is unconfirmed.
- **Abstract or bibliographic data only**: [9] to [14].
- Before writing about the relation to SIM in a published document, obtain the original paper [4] by hand and check the convergence condition and the definition of S.

## References

1. [Proverbio, Bernardini, Sarti, EUSIPCO 2020](https://www.eurasip.org/Proceedings/Eusipco/Eusipco2020/pdfs/0000151.pdf) — a restatement of SIM, and a way to update S less often
2. [Massi, Manino, Bernardini, DAFx24](https://pure.manchester.ac.uk/ws/portalfiles/portal/338508294/main_v5_camera_ready.pdf) — a restatement of SIM and its convergence condition
3. [Schwerdtfeger, Kummert, EUSIPCO 2014](https://new.eurasip.org/Proceedings/Eusipco/Eusipco2014/HTML/papers/1569923213.pdf) — iteration by multidimensional WDF
4. [Bernardini, Maffezzoni, Daniel, Sarti, IEEE TCAS-I vol. 65 no. 4 (2018)](https://re.public.polimi.it/handle/11311/1061617) — the original SIM paper. DOI 10.1109/TCSI.2017.2756917
5. [Bernardini, Maffezzoni, Sarti, IEEE/ACM TASLP vol. 27 no. 11 (2019)](https://re.public.polimi.it/bitstream/11311/1121139/1/Bernardini_LMSDMs_VA_2019_Iris.pdf) — extension to dynamic circuits
6. [Giampiccolo et al., Int. J. Circuit Theory Appl. (2022)](https://onlinelibrary.wiley.com/doi/full/10.1002/cta.3146) — HSIM
7. [Giampiccolo, Natoli, Bernardini, Sarti, JAES vol. 70 no. 6 (2022)](https://re.public.polimi.it/handle/11311/1217627) — parallelization of HSIM
8. Albertini, Bernardini, Sarti, AES 150th Convention (2021) — convergence analysis. Confirmed as a reference of [2]. URL not obtained
9. [Hui, Christopoulos, Proc. IEE A vol. 139 no. 6 (1992)](https://repository.hku.hk/handle/10722/136928) — circuit simulation by TLM
10. [Fung, Hui, stub-link conversion](https://typeset.io/pdf/norton-tlm-based-stub-link-conversion-technique-3jiq6oxc68.pdf) and [parallelization](https://www.witpress.com/elibrary/wit-transactions-on-engineering-sciences/3/13250)
11. [Smith, Rocchesso, junctions of digital waveguide networks](https://ccrma.stanford.edu/~jos/wgj/)
12. [Gander, Ruehli, optimized waveform relaxation](https://research.ibm.com/publications/optimized-waveform-relaxation-methods-for-rc-type-circuits) and [the follow-up by Al-Khaleel et al.](https://arxiv.org/abs/2001.04949)
13. [Schutt-Ainé, LIM](https://experts.illinois.edu/en/publications/latency-insertion-method-lim-for-the-fast-transient-simulation-of/)
14. [Alshaya et al., ISCAS 2016](https://ieeexplore.ieee.org/document/7527483) — a WDF emulator on an FPGA
15. [Olsen, Werner, Smith, DAFx16](https://www.dafx.de/paper-archive/2016/dafxpapers/39-DAFx-16_paper_14-PN.pdf) — solving several nonlinearities together
