# GPU-Eignung des Sport225-Patch-Solvers

Quellen zur Laufzeitanalyse vom 06.12.2026.

- NVIDIA beschreibt den Aufwand für Transfers zwischen Host und GPU und die Rundungsunterschiede bei fusionierter Multiplikation und Addition. Das begründet, den Zustand über mehrere Schritte im Grafikspeicher zu halten und die Ergebnisse mit dem CPU-Referenzlauf zu vergleichen. [CUDA C++ Best Practices Guide](https://docs.nvidia.com/cuda/cuda-c-best-practices-guide/)
- MathWorks dokumentiert die Einbindung eigener CUDA-Kernel über MEX in MATLAB. Für den von der vorhandenen Sport225-DLL ausgeführten Solver ist die native Schnittstelle der Ansatzpunkt. [GPU CUDA and MEX Programming](https://www.mathworks.com/help/parallel-computing/gpu-cuda-and-mex-programming.html)

Die projektspezifische Laufzeitbasis ist der [Sport225-Vollaufbau mit vier CPU-Workern](sport225-parallel-full-20261206.json). Der gekoppelte CUDA-Versuch auf einer RTX 3060 rechnete bitgleich und war in drei Paaren langsamer als sechs CPU-Worker. [Laufzeit und geprüfte Zustände](sport225-cuda-coupled-20261206.json)
