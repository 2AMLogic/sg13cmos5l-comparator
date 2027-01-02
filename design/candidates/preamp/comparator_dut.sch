v {xschem version=3.4.7 file_version=1.2}
G {}
K {}
V {}
S {}
E {}
C {devices/iopin.sym} -400 0 0 0 {name=P1 lab=vinp}
C {devices/iopin.sym} -400 40 0 0 {name=P2 lab=vinn}
C {devices/iopin.sym} -400 80 0 0 {name=P3 lab=clk}
C {devices/iopin.sym} -400 120 0 0 {name=P4 lab=ibias}
C {devices/iopin.sym} -400 160 0 0 {name=P5 lab=dout}
C {devices/iopin.sym} -400 200 0 0 {name=P6 lab=doutb}
C {devices/iopin.sym} -400 240 0 0 {name=P7 lab=vdd}
C {devices/iopin.sym} -400 280 0 0 {name=P8 lab=vss}
T {comparator_dut -- tail-bias reference + static preamplifier + the unchanged StrongARM core (issue #5 candidate)} -400 -80 0 0 0.6 0.6 {}
C {sg13cmos5l_pr/sg13_lv_nmos.sym} 0 200 0 0 {name=MB model=sg13_lv_nmos w=10u l=0.5u ng=1 m=1 spiceprefix=X}
C {devices/lab_pin.sym} 20 170 2 0 {name=MB_d lab=ibias}
C {devices/lab_pin.sym} -20 200 0 0 {name=MB_g lab=ibias}
C {devices/lab_pin.sym} 20 230 2 0 {name=MB_s lab=vss}
C {devices/lab_pin.sym} 20 200 2 0 {name=MB_b lab=vss}
C {sg13cmos5l_pr/sg13_lv_nmos.sym} 200 200 0 0 {name=MPT model=sg13_lv_nmos w=10u l=0.5u ng=1 m=1 spiceprefix=X}
C {devices/lab_pin.sym} 220 170 2 0 {name=MPT_d lab=ptail}
C {devices/lab_pin.sym} 180 200 0 0 {name=MPT_g lab=ibias}
C {devices/lab_pin.sym} 220 230 2 0 {name=MPT_s lab=vss}
C {devices/lab_pin.sym} 220 200 2 0 {name=MPT_b lab=vss}
C {sg13cmos5l_pr/sg13_lv_nmos.sym} 400 200 0 0 {name=MP1 model=sg13_lv_nmos w=12u l=0.34u ng=1 m=1 spiceprefix=X}
C {devices/lab_pin.sym} 420 170 2 0 {name=MP1_d lab=pon}
C {devices/lab_pin.sym} 380 200 0 0 {name=MP1_g lab=vinp}
C {devices/lab_pin.sym} 420 230 2 0 {name=MP1_s lab=ptail}
C {devices/lab_pin.sym} 420 200 2 0 {name=MP1_b lab=vss}
C {sg13cmos5l_pr/sg13_lv_nmos.sym} 600 200 0 0 {name=MP2 model=sg13_lv_nmos w=12u l=0.34u ng=1 m=1 spiceprefix=X}
C {devices/lab_pin.sym} 620 170 2 0 {name=MP2_d lab=pop}
C {devices/lab_pin.sym} 580 200 0 0 {name=MP2_g lab=vinn}
C {devices/lab_pin.sym} 620 230 2 0 {name=MP2_s lab=ptail}
C {devices/lab_pin.sym} 620 200 2 0 {name=MP2_b lab=vss}
C {sg13cmos5l_pr/sg13_lv_pmos.sym} 800 200 0 0 {name=MPL1 model=sg13_lv_pmos w=1.5u l=1u ng=1 m=1 spiceprefix=X}
C {devices/lab_pin.sym} 820 230 2 0 {name=MPL1_d lab=pon}
C {devices/lab_pin.sym} 780 200 0 0 {name=MPL1_g lab=vss}
C {devices/lab_pin.sym} 820 170 2 0 {name=MPL1_s lab=vdd}
C {devices/lab_pin.sym} 820 200 2 0 {name=MPL1_b lab=vdd}
C {sg13cmos5l_pr/sg13_lv_pmos.sym} 1000 200 0 0 {name=MPL2 model=sg13_lv_pmos w=1.5u l=1u ng=1 m=1 spiceprefix=X}
C {devices/lab_pin.sym} 1020 230 2 0 {name=MPL2_d lab=pop}
C {devices/lab_pin.sym} 980 200 0 0 {name=MPL2_g lab=vss}
C {devices/lab_pin.sym} 1020 170 2 0 {name=MPL2_s lab=vdd}
C {devices/lab_pin.sym} 1020 200 2 0 {name=MPL2_b lab=vdd}
C {comparator.sym} 200 760 0 0 {name=x1}
C {devices/lab_pin.sym} 150 690 0 0 {name=x1_vinp lab=pop}
C {devices/lab_pin.sym} 150 710 0 0 {name=x1_vinn lab=pon}
C {devices/lab_pin.sym} 150 730 0 0 {name=x1_clk lab=clk}
C {devices/lab_pin.sym} 150 750 0 0 {name=x1_vbias lab=ibias}
C {devices/lab_pin.sym} 150 770 0 0 {name=x1_dout lab=dout}
C {devices/lab_pin.sym} 150 790 0 0 {name=x1_doutb lab=doutb}
C {devices/lab_pin.sym} 150 810 0 0 {name=x1_vdd lab=vdd}
C {devices/lab_pin.sym} 150 830 0 0 {name=x1_vss lab=vss}
