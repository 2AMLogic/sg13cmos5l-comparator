#!/usr/bin/env bash
# Three small-signal noise probes behind the density calibration
# (sim/topology-comparison/README.md). Single devices and one operating point
# each, so they run on this host:
#
#     source sim/env.sh && sim/topology-comparison/calibration/probe.sh
#
# Writes device-noise.txt, submodel-spectrum.txt and preamp-spectrum.txt next
# to this script.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../../.." && pwd)"
models="$PDK_ROOT/$PDK/libs.tech/ngspice"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# 1. Drain noise of one transistor against 4kT*gm, at four gate voltages.
{
  echo "# S_id / (4 k T gm) of one device, Vds = 0.5 V; ngspice .noise on the PDK model"
  echo "# corner temp_C type W L | Vgs_V Id_A gm_S Vth_V | ratio at 1 MHz, 100 MHz, 10 GHz"
  for c in "mos_tt 27 nmos 12u 0.34u" "mos_ss -40 nmos 12u 0.34u" "mos_ff 125 nmos 12u 0.34u" \
           "mos_tt 27 nmos 3u 0.13u" "mos_tt 27 pmos 3u 0.13u" "mos_tt 27 pmos 1.5u 1u"; do
    set -- $c
    sgn=1; [ "$3" = pmos ] && sgn=-1
    cat > "$tmp/dev.cir" <<DECK
device noise probe
.lib $models/models/cornerMOSlv.lib $1
.temp $2
vd d 0 {$sgn*0.5}
vg g 0 {$sgn*0.4} ac 1
H1 out 0 vd 1
XM1 d g 0 0 sg13_lv_$3 w=$4 l=$5 ng=1 m=1
.control
pre_osdi $models/osdi/psp103.osdi
set num_threads=1
foreach vgs 0.30 0.40 0.50 0.60
  alter vg dc=\$vgs*$sgn
  op
  let id=abs(@n.xm1.nsg13_lv_$3[ids])
  let gm=@n.xm1.nsg13_lv_$3[gm]
  let vth=@n.xm1.nsg13_lv_$3[vth]
  noise v(out) vg dec 1 1e5 1e10
  setplot noise1
  let g1=onoise_spectrum[1]
  let g3=onoise_spectrum[3]
  let g5=onoise_spectrum[5]
  setplot op1
  let kt4=4*1.380649e-23*(273.15+$2)
  let r1=noise1.g1*noise1.g1/(kt4*gm)
  let r3=noise1.g3*noise1.g3/(kt4*gm)
  let r5=noise1.g5*noise1.g5/(kt4*gm)
  echo "$c | \$vgs \$&id \$&gm \$&vth | \$&r1 \$&r3 \$&r5"
  destroy all
end
.endc
.end
DECK
    (cd "$tmp" && ngspice -b dev.cir 2>&1 | grep -E "^mos_" | grep -v "Unknown model")
  done
} > "$here/device-noise.txt"

# 2. Output noise spectrum of the loop-broken sub-model, the bench from which
#    sg13g2-comparator takes its input noise density (spectrum index 120 of
#    "dec 20 1 1e9", which is 1 MHz).
cat > "$tmp/sub.cir" <<DECK
loop-broken sub-model noise spectrum, tt 27 C 1.2 V
.lib $models/models/cornerMOSlv.lib mos_tt
.temp 27
.include $repo/sim/topology-comparison/netlists/baseline.spice
vsup vdd 0 dc 1.2
vcm  cm 0 dc 0.6
vd   vd 0 dc 0 ac 1
Eap  ap cm vd 0 0.5
Ean  an cm vd 0 -0.5
ib   vdd ibn dc 20u
Xa   ap an ibn aop aon vdd 0 comparator_dut_analog
vclk clk 0 dc 0
Xl   aop aon clk doutl doutbl vdd 0 comparator_dut_latch
Cwp aop 0 10f
Cwn aon 0 10f
.control
pre_osdi $models/osdi/psp103.osdi
set num_threads=1
ac dec 1 1 1e10
let av=vm(aop,aon)
noise v(aop,aon) vd dec 1 1 1e10
setplot noise1
let k=0
echo "# frequency_Hz output_density_V_per_rtHz gain input_density_V_per_rtHz"
while k < length(frequency)
  let f=frequency[k]
  let o=onoise_spectrum[k]
  let a=ac1.av[k]
  let i=o/a
  echo "\$&f \$&o \$&a \$&i"
  let k=k+1
end
.endc
.end
DECK
(cd "$tmp" && ngspice -b sub.cir 2>&1 | grep -E "^#|^[0-9]" | grep -v "Unknown") > "$here/submodel-spectrum.txt"
# 3. Input-referred noise spectrum of the preamplifier stage alone: the
#    candidate DUT with the latch held in reset (clock low), output taken at
#    the preamplifier's own output nodes.
cat > "$tmp/pre.cir" <<DECK
preamplifier stage noise spectrum, tt 27 C 1.2 V, latch in reset
.lib $models/models/cornerMOSlv.lib mos_tt
.temp 27
.include $repo/design/candidates/preamp.spice
vsup vdd 0 dc 1.2
vcm  cm 0 dc 0.6
vd   vd 0 dc 0 ac 1
Eap  ap cm vd 0 0.5
Ean  an cm vd 0 -0.5
ib   vdd ibn dc 20u
vclk clk 0 dc 0
X0   ap an clk ibn dout doutb vdd 0 comparator_dut
.control
pre_osdi $models/osdi/psp103.osdi
set num_threads=1
ac dec 1 1 1e10
let av=vm(x0.pop,x0.pon)
noise v(x0.pop,x0.pon) vd dec 1 1 1e10
setplot noise1
let k=0
echo "# frequency_Hz output_density_V_per_rtHz gain input_density_V_per_rtHz"
while k < length(frequency)
  let f=frequency[k]
  let o=onoise_spectrum[k]
  let a=ac1.av[k]
  let i=o/a
  echo "\$&f \$&o \$&a \$&i"
  let k=k+1
end
.endc
.end
DECK
(cd "$tmp" && ngspice -b pre.cir 2>&1 | grep -E "^#|^[0-9]" | grep -v "Unknown") > "$here/preamp-spectrum.txt"
echo "wrote device-noise.txt, submodel-spectrum.txt and preamp-spectrum.txt in $here"
