D=~/lookup-test; mkdir -p $D; C=~/floorplan/shams/harness/pmu_harness
gcc -O2 $C/pmu.c $C/checkpoints_example.c -o $D/normal -pthread -lm
gcc -O2 -falign-loops=64 -falign-functions=64 $C/pmu.c $C/checkpoints_example.c -o $D/aligned -pthread -lm
for i in $(seq 1 20); do
  PMU_CSV=$D/normal-random-$i.csv  $D/normal > /dev/null 2>&1
  PMU_CSV=$D/normal-fixed-$i.csv   setarch -R $D/normal > /dev/null 2>&1
  PMU_CSV=$D/aligned-random-$i.csv $D/aligned > /dev/null 2>&1
done
python3 - <<'P'
import csv,glob,os
for name in ('normal-random','normal-fixed','aligned-random'):
  R=[r for f in glob.glob(os.path.expanduser('~/lookup-test/'+name+'-*.csv')) for r in csv.DictReader(open(f)) if r['section']=='lookup']
  v=lambda k: sorted(float(r[k] or 0) for r in R)
  print(name, len(R), 'runs')
  print('  front-end %', *['%.1f'%x for x in v('frontend_pct')])
  print('  memory %   ', *['%.1f'%x for x in v('memory_pct')])
  print('  ms per call %.4f..%.4f'%(v('time_ms')[0], v('time_ms')[-1]))
P
