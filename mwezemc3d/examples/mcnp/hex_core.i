MwezeMC3D example - small hexagonal (VVER-like) core, LAT=2
c ---- universe 1: fuel pin in hexagonal water cell
1   1 -10.4  -1         u=1 imp:n=1   $ fuel
2   2 -6.5    1 -2      u=1 imp:n=1   $ clad
3   3 -0.72   2         u=1 imp:n=1   $ water
c ---- universe 2: water channel
4   3 -0.72  -3         u=2 imp:n=1   $ central water channel
5   2 -6.5    3 -4      u=2 imp:n=1   $ steel tube wall
6   3 -0.72   4         u=2 imp:n=1   $ water
c ---- universe 5: hexagonal lattice, pitch 1.275
10  0  -11 12 -13 14 -15 16  lat=2 u=5 imp:n=1
       fill=-4:4 -4:4 0:0
       5 5 5 5 1 1 1 1 1
       5 5 5 1 1 1 1 1 1
       5 5 1 1 1 1 1 1 1
       5 1 1 1 1 1 1 1 1
       1 1 1 1 2 1 1 1 1
       1 1 1 1 1 1 1 1 5
       1 1 1 1 1 1 1 5 5
       1 1 1 1 1 1 5 5 5
       1 1 1 1 1 5 5 5 5
c ---- real world
20  0       -20 -30 31    fill=5 imp:n=1   $ hexagonal assembly
21  2 -7.9  -21 #20 -30 31     imp:n=1     $ hexagonal steel wrapper
22  3 -0.72 -22 #20 #21        imp:n=1     $ water around
99  0        22                imp:n=0

c ---- surfaces
1   cz 0.38
2   cz 0.455
3   cz 0.30
4   cz 0.45
11  px  0.6375
12  px -0.6375
13  p   0.5  0.8660254  0  0.6375
14  p   0.5  0.8660254  0 -0.6375
15  p  -0.5  0.8660254  0  0.6375
16  p  -0.5  0.8660254  0 -0.6375
20  rhp 0 0 -40  0 0 80  3.3775 1.95 0
21  rhp 0 0 -40  0 0 80  3.6373 2.1 0
22  rcc 0 0 -50  0 0 100 6.5
30  pz  40
31  pz -40

m1 92235.80c 0.04 92238.80c 0.96 8016.80c 2   $ UO2
m2 26000.50c 1                               $ steel
m3 1001.80c 2 8016.80c 1                     $ water
