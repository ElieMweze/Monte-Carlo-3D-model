MwezeMC3D example - transport cask on a concrete pad (macrobodies, LIKE BUT, TRCL)
c ---------------------------------------------------------------- cells
1   1  -10.4   -1                imp:n=1   $ fuel rod (centre)
2   like 1 but trcl=(12 0 0)               $ fuel rods placed with TRCL
3   like 1 but trcl=(6 10.392 0)
4   like 1 but trcl=(-6 10.392 0)
5   like 1 but trcl=(-12 0 0)
6   like 1 but trcl=(-6 -10.392 0)
7   like 1 but trcl=(6 -10.392 0)
10  6  -0.0012  -2  #1 #2 #3 #4 #5 #6 #7   imp:n=1   $ helium-filled cavity
11  2  -7.9     -3  2               imp:n=1   $ inner steel shell
12  3  -11.34   -4  3               imp:n=1   $ lead gamma shield
13  2  -7.9     -5  4               imp:n=1   $ outer steel shell
14  2  -7.9     -6                  imp:n=1   $ bolted lid
15  2  -7.9     -7                  imp:n=1   $ lifting handle (torus)
16  2  -7.9     -8                  imp:n=1   $ trunnion +x
17  like 16 but trcl=(0 0 0  -1 0 0  0 -1 0  0 0 1)   $ trunnion -x (rotated)
18  4  -2.3     -9                  imp:n=1   $ concrete pad
19  5  -1.0     -10                 imp:n=1   $ water-filled detector sphere
20  2  -7.9     -11  5              imp:n=1   $ conical neutron shield ring
21  0  -50  5 6 7 8 9 10 11 #17     imp:n=1   $ air (void) around
99  0   50                          imp:n=0   $ graveyard

c ---------------------------------------------------------------- surfaces
1   rcc  0 0 10   0 0 160   4.5
2   rcc  0 0 5    0 0 170   20
3   rcc  0 0 2    0 0 176   23
4   rcc  0 0 0    0 0 180   33
5   rcc  0 0 -5   0 0 190   38
6   rcc  0 0 185  0 0 8     40
7   tz   0 0 196  14 3 3
8   rcc  38 0 140  14 0 0   7
9   rpp  -90 90 -90 90 -40 -5
10  sph  70 60 40 15
11  trc  0 0 30   0 0 40   45 41
50  so   400

c ---------------------------------------------------------------- data
m1  92238.80c 0.97 92235.80c 0.03 8016.80c 2   $ UO2 fuel
m2  26000.50c 0.7 24000.50c 0.19 28000.50c 0.11 $ Stainless steel
m3  82000.50c 1                                $ Lead
m4  1001.80c 0.17 8016.80c 0.6 14000.60c 0.2 20000.60c 0.03 $ Concrete
m5  1001.80c 2 8016.80c 1                      $ Water
m6  2004.80c 1                                 $ Helium
nps 1e6
