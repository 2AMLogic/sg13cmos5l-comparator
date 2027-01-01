v {xschem version=3.4.7 file_version=1.2}
G {}
K {}
V {}
S {}
E {}
T {NETLIST-ASSEMBLY CELL -- instantiates comparator_dut once so that klt netlist emits
its .subckt blocks; never simulated (design/netlist.py).} -400 -160 0 0 0.4 0.4 {}
C {comparator_dut.sym} 0 200 0 0 {name=x1}
C {devices/lab_pin.sym} -50 130 0 0 {name=x1_vinp lab=comparator_dut_vinp}
C {devices/lab_pin.sym} -50 150 0 0 {name=x1_vinn lab=comparator_dut_vinn}
C {devices/lab_pin.sym} -50 170 0 0 {name=x1_clk lab=comparator_dut_clk}
C {devices/lab_pin.sym} -50 190 0 0 {name=x1_ibias lab=comparator_dut_ibias}
C {devices/lab_pin.sym} -50 210 0 0 {name=x1_dout lab=comparator_dut_dout}
C {devices/lab_pin.sym} -50 230 0 0 {name=x1_doutb lab=comparator_dut_doutb}
C {devices/lab_pin.sym} -50 250 0 0 {name=x1_vdd lab=comparator_dut_vdd}
C {devices/lab_pin.sym} -50 270 0 0 {name=x1_vss lab=comparator_dut_vss}
