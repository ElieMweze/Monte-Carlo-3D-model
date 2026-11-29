MwezeMC3D example - 9x9 PWR mini fuel assembly with a partly inserted control rod
c =====================================================================
c  CELLS
c =====================================================================
c ---- universe 1 : fuel pin
1   1  -10.40   -1        u=1 imp:n=1     $ UO2 fuel pellet
2   0           1  -2     u=1 imp:n=1     $ helium gap
3   2  -6.55    2  -3     u=1 imp:n=1     $ Zircaloy-4 cladding
4   3  -0.74    3         u=1 imp:n=1     $ borated water
c ---- universe 2 : empty guide tube
5   3  -0.74   -4         u=2 imp:n=1     $ water inside guide tube
6   2  -6.55    4  -5     u=2 imp:n=1     $ guide tube wall
7   3  -0.74    5         u=2 imp:n=1     $ moderator
c ---- universe 3 : guide tube with a control rod inserted from the top
8   4  -2.52   -6  50     u=3 imp:n=1     $ B4C absorber (z > 0)
9   3  -0.74   -6 -50     u=3 imp:n=1     $ water below the rod tip
10  0           6  -4     u=3 imp:n=1     $ gap
11  2  -6.55    4  -5     u=3 imp:n=1     $ guide tube wall
12  3  -0.74    5         u=3 imp:n=1     $ moderator
c ---- universe 10 : the square lattice
20  0  -10  11 -12  13   lat=1  u=10  imp:n=1
       fill=-4:4 -4:4 0:0
      1 1 1 1 1 1 1 1 1
      1 1 1 1 2 1 1 1 1
      1 1 2 1 1 1 2 1 1
      1 1 1 1 1 1 1 1 1
      1 2 1 1 3 1 1 2 1
      1 1 1 1 1 1 1 1 1
      1 1 2 1 1 1 2 1 1
      1 1 1 1 2 1 1 1 1
      1 1 1 1 1 1 1 1 1
c ---- real world
30  0           -40        fill=10 imp:n=1     $ active zone window
31  5  -7.90    -41        imp:n=1             $ bottom nozzle (steel)
32  5  -7.90    -42        imp:n=1             $ top nozzle (steel)
33  3  -0.74    -43 40 41 42  imp:n=1          $ water reflector
99  0            43        imp:n=0             $ graveyard

c =====================================================================
c  SURFACES
c =====================================================================
1   cz   0.4096
2   cz   0.4180
3   cz   0.4750
4   cz   0.5610
5   cz   0.6020
6   cz   0.4330
50  pz   0.0
10  px   0.63
11  px  -0.63
12  py   0.63
13  py  -0.63
40  rpp -5.67 5.67  -5.67 5.67  -60 60
41  rpp -5.67 5.67  -5.67 5.67  -68 -60
42  rpp -5.67 5.67  -5.67 5.67   60  68
43  rpp -9.0  9.0   -9.0  9.0   -80  80

c =====================================================================
c  DATA
c =====================================================================
m1   92235.80c 0.04  92238.80c 0.96  8016.80c 2.0     $ UO2 4% enriched
m2   40000.66c 0.98  50000.42c 0.015 26000.50c 0.005  $ Zircaloy-4
m3   1001.80c 2.0  8016.80c 1.0  5010.80c 1.0e-4      $ Borated water
mt3  lwtr.20t
m4   5010.80c 0.8  5011.80c 3.2  6000.80c 1.0         $ B4C absorber
m5   26000.50c 0.70  24000.50c 0.19  28000.50c 0.11   $ Stainless steel 304
kcode 10000 1.0 50 250
ksrc  0 0 0
