
#############################################################################
# RADIA Python Example: Parallel Design Scan / Optimization of a Hybrid Undulator
# with mpi4py (task parallelism). Based on RADIA_TestParallel01b_mpi4py.py
# v 0.01c
#
# Two modes, chosen on the command line:
#   scan      every combination of the values in SCAN (gap, Br, pole/magnet sizes ...)
#   optimize  scipy differential evolution over the ranges in OPT['vars'];
#             each generation's candidates are evaluated in parallel
#
# For every design the script reports: Bz(0), peak Bz, K, the vertical force
# on the upper jaw (attraction < 0), the magnet volume and the run times.
#
# Each MPI process builds, relaxes and evaluates whole designs on its own;
# Radia runs serially inside each process, so rad.UtiMPI is NOT used.
#
# Run (MS-MPI on Windows, Open MPI on Mac):
#   mpiexec -n 8 python RADIA_TestParallel01c_mpi4py.py scan
#   mpiexec -n 8 python RADIA_TestParallel01c_mpi4py.py optimize
# Options: --quick (coarse 3-period model, to test the set-up), --no-plot,
#          --out <folder> (default: design_results)
# Without mpiexec / mpi4py it runs serially.
#############################################################################

from __future__ import absolute_import, division, print_function
import radia as rad
from math import *
import time, os, sys, csv, json, itertools, argparse

try:
    from mpi4py import MPI
    comMPI = MPI.COMM_WORLD
    rank = comMPI.Get_rank()
    nProc = comMPI.Get_size()
except Exception as e:
    print('mpi4py not available (%s) -> running serially in one process.' % e)
    comMPI = None; rank = 0; nProc = 1

#*********************************Geometry
def HybridUndCenPart(_gap, _gap_ofst, _nper, _air, _lp, _ch_p, _np, _np_tip, _mp, _cp, _lm, _ch_m_xz, _ch_m_yz, _ch_m_yz_r, _nm, _mm, _cm, _use_ex_sym=False):

    zer = [0,0,0]
    grp = rad.ObjCnt([])

    y = _lp[1]/4
    initM = [0,-1,0]

    pole = rad.ObjFullMag([_lp[0]/4,y,-_lp[2]/2-_gap/2-_ch_p], [_lp[0]/2,_lp[1]/2,_lp[2]], zer, [_np[0],int(_np[1]/2+0.5),_np[2]], grp, _mp, _cp)

    if(_ch_p > 0.): #Pole Tip
        poleTip = rad.ObjThckPgn(_lp[0]/4, _lp[0]/2,
                                 [[y-_lp[1]/4,-_gap/2-_ch_p],
                                  [y-_lp[1]/4,-_gap/2],
                                  [y+_lp[1]/4-_ch_p,-_gap/2],
                                  [y+_lp[1]/4,-_gap/2-_ch_p]], zer)
        rad.ObjDivMag(poleTip, [_np_tip[0],int(_np_tip[1]/2+0.5),_np_tip[2]]); rad.MatApl(poleTip, _mp); rad.ObjDrwAtr(poleTip, _cp); rad.ObjAddToCnt(grp, [poleTip])

    y += _lp[1]/4+_air+_lm[1]/2

    for i in range(_nper):
        magnet = rad.ObjThckPgn(_lm[0]/4, _lm[0]/2,
                                [[y+_lm[1]/2-_ch_m_yz_r*_ch_m_yz,-_gap/2-_gap_ofst],
                                 [y+_lm[1]/2,-_gap/2-_gap_ofst-_ch_m_yz],
                                 [y+_lm[1]/2,-_gap/2-_gap_ofst-_lm[2]+_ch_m_yz],
                                 [y+_lm[1]/2-_ch_m_yz_r*_ch_m_yz,-_gap/2-_gap_ofst-_lm[2]],
                                 [y-_lm[1]/2+_ch_m_yz_r*_ch_m_yz,-_gap/2-_gap_ofst-_lm[2]],
                                 [y-_lm[1]/2,-_gap/2-_gap_ofst-_lm[2]+_ch_m_yz],
                                 [y-_lm[1]/2,-_gap/2-_gap_ofst-_ch_m_yz],
                                 [y-_lm[1]/2+_ch_m_yz_r*_ch_m_yz,-_gap/2-_gap_ofst]], initM)
        #Cuting Magnet Corners
        magnet = rad.ObjCutMag(magnet, [_lm[0]/2-_ch_m_xz,0,-_gap/2-_gap_ofst], [1,0,1])[0]
        magnet = rad.ObjCutMag(magnet, [_lm[0]/2-_ch_m_xz,0,-_gap/2-_gap_ofst-_lm[2]], [1,0,-1])[0]
        
        rad.ObjDivMag(magnet, _nm); rad.MatApl(magnet, _mm); rad.ObjDrwAtr(magnet, _cm); rad.ObjAddToCnt(grp, [magnet])

        initM[1] *= -1
        y += _lm[1]/2+_lp[1]/2+_air;

        if(i < _nper-1):
            pole = rad.ObjFullMag([_lp[0]/4,y,-_lp[2]/2-_gap/2-_ch_p], [_lp[0]/2,_lp[1],_lp[2]], zer, _np, grp, _mp, _cp)

            if(_ch_p > 0.): #Pole Tip
                poleTip = rad.ObjThckPgn(_lp[0]/4, _lp[0]/2,
                                         [[y-_lp[1]/2,-_gap/2-_ch_p],
                                          [y-_lp[1]/2+_ch_p,-_gap/2],
                                          [y+_lp[1]/2-_ch_p,-_gap/2],
                                          [y+_lp[1]/2,-_gap/2-_ch_p]], zer)
                rad.ObjDivMag(poleTip, _np_tip); rad.MatApl(poleTip, _mp); rad.ObjDrwAtr(poleTip, _cp); rad.ObjAddToCnt(grp, [poleTip])
	
            y += _lm[1]/2+_lp[1]/2+_air;

    y -= _lp[1]/4
    pole = rad.ObjFullMag([_lp[0]/4,y,-_lp[2]/2-_gap/2-_ch_p], [_lp[0]/2,_lp[1]/2,_lp[2]], zer, [_np[0],int(_np[1]/2+0.5),_np[2]], grp, _mp, _cp)
    if(_ch_p > 0.): #Pole Tip
        poleTip = rad.ObjThckPgn(_lp[0]/4, _lp[0]/2,
                                 [[y-_lp[1]/4,-_gap/2-_ch_p],
                                  [y-_lp[1]/4+_ch_p,-_gap/2],
                                  [y+_lp[1]/4,-_gap/2],
                                  [y+_lp[1]/4,-_gap/2-_ch_p]], zer)
        rad.ObjDivMag(poleTip, [_np_tip[0],int(_np_tip[1]/2+0.5),_np_tip[2]]); rad.MatApl(poleTip, _mp); rad.ObjDrwAtr(poleTip, _cp); rad.ObjAddToCnt(grp, [poleTip])

    #Symmetries
    if(_use_ex_sym): #Some "non-physical" mirroring (applicable for calculation of central field only)
        y += _lp[1]/4
        rad.TrfZerPerp(grp, [0,y,0], [0,1,0]) #Mirror left-right
        rad.TrfZerPerp(grp, [0,2*y,0], [0,1,0])
        
    #"Physical" symmetries (applicable also for calculation of total structure with terminations)
    rad.TrfZerPerp(grp, zer, [0,1,0]) #Mirror left-right
    #Mirror front-back
    rad.TrfZerPerp(grp, zer, [1,0,0])
    #Mirror top-bottom
    rad.TrfZerPara(grp, zer, [0,0,1])

    return grp


#*********************************Design parameters (all lengths in mm)
BASE = {
    'per': 14.,            #undulator period
    'nPer': 15,            #number of periods in the (central part) model
    'gap': 4.,             #magnetic gap
    'gapOffset': 0.,       #magnet retraction from the gap
    'air': 0.05,           #air space between pole and magnet (longitudinal)
    #Poles
    'poleWidth': 30.,      #x
    'poleThick': 2.1,      #y (longitudinal); magnet thickness = per/2 - poleThick - 2*air
    'poleHeight': 19.5,    #z
    'chPole': 0.1,         #pole tip chamfer (>0 adds a pole tip)
    #Magnets
    'magWidth': 45.,       #x
    'magHeight': 27.,      #z
    'magBr': 1.67,         #remanent magnetization [T]
    'magKsi': [0.05, 0.15],#susceptibilities (parallel, perpendicular); must be a list
    'chMagXZ': 3., 'chMagYZ': 0.05, 'chMagYZrat': sqrt(3.),
    #Subdivision
    'npole': [6, 6, [12, 0.18]], 'npTip': [6, 6, 1], 'nm': [3, 2, [6, 1./3.]],
    #Calculation
    'rlxPrec': 0.001, 'rlxMaxIter': 5000,
    'nyPer': 40,           #field points per period (central +-1 period is computed)
    'calcForce': True,     #vertical force on the upper jaw (rad.FldFrc, Maxwell tensor)
}

#Coarse model used with --quick (to test the whole set-up in seconds)
QUICK = {'nPer': 3, 'npole': [2, 2, [3, 0.18]], 'npTip': [2, 2, 1], 'nm': [1, 1, 2], 'nyPer': 20}

#----- Scan mode: every combination of these values is computed -----
SCAN = {
    'gap':       [4., 6., 8., 10.],
    'magBr':     [1.25, 1.40],
    'poleWidth': [25., 30.],
}

#----- Optimize mode -----
OPT = {
    'vars':  {'poleWidth': (20., 40.),    #name: (min, max); any key of BASE that is a number
              'poleThick': (1.5, 3.5),
              'magWidth':  (30., 60.)},
    'fixed': {'gap': 6., 'nPer': 5},      #overrides of BASE during the search (fewer periods = faster)
    'objective': 'max_Bpeak',             #'max_Bpeak' or 'target_K'
    'K_target': 2.0,                      #used by 'target_K'
    'Fz_max_N_per_m': None,               #e.g. 20000.: penalise |Fz| above this (N per metre of undulator)
    'w_volume': 0.,                       #>0: also penalise magnet volume (cost per cm^3)
    'popsize': 5, 'maxiter': 10, 'seed': 1,
    'final_check': True,                  #re-evaluate the best design with BASE nPer (+ OPT fixed except nPer)
}

BvsH_G = [[0.,0],[0.5,5000],[1,10000],[1.5,13000],[2,15000],[3,16500],[4,17400],[6,18500],[8,19250],[10,19800],
          [12,20250],[14,20600],[16,20900],[18,21120],[20,21250],[25,21450],[30,21590],[40,21850],[50,22000],
          [70,22170],[100,22300],[200,22500],[300,22650],[500,23000],[1000,23900],[2000,24900]] #NEOMAX pole material, B[G] vs H[G]
MvsH_T = [[b[0]*1.e-04, (b[1] - b[0])*1.e-04] for b in BvsH_G]

#*********************************Evaluation of one design
def CheckDesign(p):
    """Returns an error string if the geometry is impossible, else ''."""
    lmy = p['per']/2 - p['poleThick'] - 2*p['air']
    if lmy <= 0.2: return 'magnet thickness %.3g mm <= 0.2 (poleThick too large for the period)' % lmy
    if p['gap'] <= 0: return 'gap <= 0'
    if p['magBr'] <= 0: return 'magBr <= 0'
    if p['chMagXZ'] >= min(p['magWidth']/2, p['magHeight']): return 'magnet chamfer too large'
    for k in ('poleWidth', 'poleHeight', 'magWidth', 'magHeight'):
        if p[k] <= 0: return k + ' <= 0'
    return ''

def EvalDesign(p):
    """Build, relax and evaluate one design. Never raises: errors are returned in 'error'."""
    res = {'Bz0': nan, 'Bpeak': nan, 'K': nan, 'Fz_N': nan, 'Fz_N_per_m': nan,
           'magVol_cm3': nan, 'rlxIter': nan, 'tRlx_s': nan, 'tFld_s': nan, 'tFrc_s': nan, 'error': ''}
    err = CheckDesign(p)
    if err: res['error'] = err; return res
    try:
        rad.UtiDelAll()
        per = p['per']; nPer = int(p['nPer'])
        lp = [p['poleWidth'], p['poleThick'], p['poleHeight']]
        lm = [p['magWidth'], per/2 - p['poleThick'] - 2*p['air'], p['magHeight']]
        mp = rad.MatSatIsoTab(MvsH_T)
        mm = rad.MatLin(list(p['magKsi']), p['magBr'])
        grp = HybridUndCenPart(_gap=p['gap'], _gap_ofst=p['gapOffset'], _nper=nPer, _air=p['air'],
                               _lp=lp, _ch_p=p['chPole'], _np=p['npole'], _np_tip=p['npTip'], _mp=mp, _cp=[1,0,1],
                               _lm=lm, _ch_m_xz=p['chMagXZ'], _ch_m_yz=p['chMagYZ'], _ch_m_yz_r=p['chMagYZrat'],
                               _nm=p['nm'], _mm=mm, _cm=[0,1,1])
        t0 = time.time()
        IM = rad.RlxPre(grp)
        rlx = rad.RlxAuto(IM, p['rlxPrec'], p['rlxMaxIter'])
        res['tRlx_s'] = time.time() - t0
        res['rlxIter'] = rlx[3] if len(rlx) > 3 else nan

        #Field on axis over the central +-1 period
        t0 = time.time()
        ny = 2*int(p['nyPer']) + 1
        arY = [-per + 2*per*i/(ny - 1) for i in range(ny)]
        Bz = rad.Fld(grp, 'bz', [[0, y, 0] for y in arY])
        res['Bz0'] = rad.Fld(grp, 'bz', [0, 0, 0])
        res['Bpeak'] = max(abs(b) for b in Bz)
        res['K'] = 0.0934*res['Bpeak']*per #K = 0.934*B[T]*lambda_u[cm]
        res['tFld_s'] = time.time() - t0

        #Vertical force on the upper jaw: Maxwell-tensor force on everything inside a box
        #that encloses the upper half only (z from gap/4 upward). Negative = attraction.
        if p['calcForce']:
            t0 = time.time()
            #tight box (5 mm margins): same force, fewer field evaluations than a large box
            wx = max(p['poleWidth'], p['magWidth']) + 10.
            ly = (nPer + 2)*per + 10.
            z0 = p['gap']/4.
            hz = p['gap']/2. + p['gapOffset'] + max(p['poleHeight'] + p['chPole'], p['magHeight']) + 5. - z0
            box = rad.ObjRecMag([0, 0, z0 + hz/2], [wx, ly, hz])
            res['Fz_N'] = rad.FldFrc(grp, box)[2]
            res['Fz_N_per_m'] = res['Fz_N']/(nPer*per*1.e-3)
            res['tFrc_s'] = time.time() - t0

        #Magnet volume of the whole model (both jaws, all magnets, chamfers neglected)
        res['magVol_cm3'] = 2*nPer*lm[0]*lm[1]*lm[2]*1.e-3
        rad.UtiDelAll()
    except Exception as e:
        res['error'] = 'Radia error: %s' % e
        try: rad.UtiDelAll()
        except Exception: pass
    return res

def Design(over):
    """BASE parameters with the overrides 'over' applied."""
    p = dict(BASE); p.update(over); return p

OUT_KEYS = ['Bz0', 'Bpeak', 'K', 'Fz_N', 'Fz_N_per_m', 'magVol_cm3', 'rlxIter', 'tRlx_s', 'tFld_s', 'tFrc_s', 'error']

def WriteCSV(fname, rows, var_names):
    with open(fname, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(var_names + OUT_KEYS)
        for r in rows:
            w.writerow([r['vars'][k] for k in var_names] +
                       [('%.6g' % r['res'][k]) if isinstance(r['res'][k], float) else r['res'][k] for k in OUT_KEYS])

def Fmt(v): return ', '.join('%s=%.4g' % (k, v[k]) for k in v)

#*********************************Scan mode
def RunScan(outDir, showPlot):
    names = list(SCAN.keys())
    cases = [dict(zip(names, vals)) for vals in itertools.product(*[SCAN[k] for k in names])]
    if rank == 0:
        print('Scan: %d designs (%s) on %d process(es)\n' % (len(cases), ' x '.join('%d %s' % (len(SCAN[k]), k) for k in names), nProc))
    t0 = time.time()
    mine = []
    for i in range(rank, len(cases), nProc): #round-robin share
        r = EvalDesign(Design(cases[i]))
        mine.append({'i': i, 'vars': cases[i], 'res': r})
        print('  rank %2d: %s -> Bpeak=%.4f T, K=%.3f, Fz=%.1f N %s' % (rank, Fmt(cases[i]), r['Bpeak'], r['K'], r['Fz_N'], r['error']), flush=True)
    allRows = comMPI.gather(mine, root=0) if comMPI is not None and nProc > 1 else [mine]
    if rank != 0: return
    rows = sorted([r for lst in allRows for r in lst], key=lambda r: r['i'])
    fname = os.path.join(outDir, 'scan_results.csv'); WriteCSV(fname, rows, names)
    ok = [r for r in rows if not r['res']['error']]
    print('\nScan finished in %.1f s; %d/%d designs OK. Results: %s' % (time.time() - t0, len(ok), len(rows), os.path.abspath(fname)))
    if ok:
        b = max(ok, key=lambda r: r['res']['Bpeak'])
        print('Highest Bpeak: %s -> Bpeak=%.4f T, K=%.3f, Fz=%.4g N/m' % (Fmt(b['vars']), b['res']['Bpeak'], b['res']['K'], b['res']['Fz_N_per_m']))
    #Plot: Bpeak and force vs the first scan variable, one line per combination of the others
    try:
        import matplotlib.pyplot as plt
        x = names[0]; others = names[1:]
        groups = {}
        for r in ok: groups.setdefault(tuple(r['vars'][k] for k in others), []).append(r)
        fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
        for key, g in groups.items():
            g = sorted(g, key=lambda r: r['vars'][x])
            lab = ', '.join('%s=%g' % (k, v) for k, v in zip(others, key)) or None
            ax[0].plot([r['vars'][x] for r in g], [r['res']['Bpeak'] for r in g], 'o-', label=lab)
            ax[1].plot([r['vars'][x] for r in g], [r['res']['Fz_N_per_m']*1e-3 for r in g], 'o-', label=lab)
        xl = x + (' [T]' if x == 'magBr' else ('' if x == 'nPer' else ' [mm]'))
        ax[0].set_xlabel(xl); ax[0].set_ylabel('Peak Bz [T]'); ax[0].grid(alpha=0.3)
        ax[1].set_xlabel(xl); ax[1].set_ylabel('Fz on upper jaw [kN/m] (< 0: attraction)'); ax[1].grid(alpha=0.3)
        if 1 < len(groups) <= 10: ax[0].legend(fontsize=7)
        fig.tight_layout(); fig.savefig(os.path.join(outDir, 'scan.png'), dpi=150)
        if showPlot: plt.show()
    except Exception as e:
        print('Plotting skipped:', e)

#*********************************Optimize mode
def Cost(res):
    """Smaller is better. Edit here to change the design goal."""
    if res['error'] or res['Bpeak'] != res['Bpeak']: return 1.e3 #failed / impossible design
    if OPT['objective'] == 'max_Bpeak': c = -res['Bpeak']
    elif OPT['objective'] == 'target_K': c = (res['K'] - OPT['K_target'])**2
    else: raise ValueError('unknown objective ' + OPT['objective'])
    if OPT['Fz_max_N_per_m'] and res['Fz_N_per_m'] == res['Fz_N_per_m']:
        excess = abs(res['Fz_N_per_m']) - OPT['Fz_max_N_per_m']
        if excess > 0: c += 10.*excess/OPT['Fz_max_N_per_m']
    c += OPT['w_volume']*res['magVol_cm3']
    return c

def _EvalShare(X, varNames):
    """Each process evaluates its round-robin share of the candidate list X; rank 0 gets all results."""
    mine = []
    for i in range(rank, len(X), nProc):
        v = dict(zip(varNames, [float(a) for a in X[i]]))
        r = EvalDesign(Design(dict(OPT['fixed'], **v)))
        mine.append({'i': i, 'vars': v, 'res': r, 'cost': Cost(r)})
    allRows = comMPI.gather(mine, root=0) if comMPI is not None and nProc > 1 else [mine]
    if rank == 0: return sorted([r for lst in allRows for r in lst], key=lambda r: r['i'])
    return None

def RunOptimize(outDir, showPlot):
    varNames = list(OPT['vars'].keys())
    bounds = [OPT['vars'][k] for k in varNames]
    if rank != 0: #worker loop: evaluate whatever rank 0 broadcasts until told to stop
        while True:
            cmd, X = comMPI.bcast(None, root=0)
            if cmd == 'stop': return
            _EvalShare(X, varNames)

    try:
        from scipy.optimize import differential_evolution
    except ImportError:
        if comMPI is not None: comMPI.bcast(('stop', None), root=0)
        sys.exit('optimize mode needs scipy:  python -m pip install scipy')

    history = []
    def ParallelMap(func, X): #used by scipy as 'workers'; func is ignored, Cost(EvalDesign()) is used
        X = [list(x) for x in X]
        if comMPI is not None and nProc > 1: comMPI.bcast(('eval', X), root=0)
        rows = _EvalShare(X, varNames)
        for r in rows:
            history.append(r)
            print('  eval %4d: %s -> Bpeak=%.4f T, K=%.3f, Fz=%.4g N/m, cost=%.5g %s' %
                  (len(history), Fmt(r['vars']), r['res']['Bpeak'], r['res']['K'], r['res']['Fz_N_per_m'], r['cost'], r['res']['error']), flush=True)
        return [r['cost'] for r in rows]

    print('Optimize (%s) over %s with fixed %s on %d process(es)\n' % (OPT['objective'], Fmt({k: 0 for k in varNames}).replace('=0', ''), OPT['fixed'], nProc))
    t0 = time.time()
    try:
        sol = differential_evolution(lambda x: 0., bounds, workers=ParallelMap, updating='deferred',
                                     popsize=OPT['popsize'], maxiter=OPT['maxiter'], seed=OPT['seed'],
                                     polish=False, tol=1e-4)
    finally:
        if comMPI is not None and nProc > 1: comMPI.bcast(('stop', None), root=0)

    best = min(history, key=lambda r: r['cost'])
    print('\nOptimization finished in %.1f s, %d evaluations (%s)' % (time.time() - t0, len(history), sol.message))
    print('Best: %s -> Bpeak=%.4f T, K=%.3f, Fz=%.4g N/m, cost=%.5g' % (Fmt(best['vars']), best['res']['Bpeak'], best['res']['K'], best['res']['Fz_N_per_m'], best['cost']))
    WriteCSV(os.path.join(outDir, 'optimize_history.csv'), history, varNames)
    out = {'objective': OPT['objective'], 'fixed': OPT['fixed'], 'best_vars': best['vars'], 'best_result': best['res'], 'best_cost': best['cost']}

    if OPT['final_check']: #full-length model on rank 0
        fixedFull = dict(OPT['fixed']); fixedFull.pop('nPer', None)
        rf = EvalDesign(Design(dict(fixedFull, **best['vars'])))
        print('Final check with nPer=%d: Bpeak=%.4f T, K=%.3f, Fz=%.4g N/m %s' % (BASE['nPer'], rf['Bpeak'], rf['K'], rf['Fz_N_per_m'], rf['error']))
        out['final_check'] = rf
    with open(os.path.join(outDir, 'optimize_best.json'), 'w') as f: json.dump(out, f, indent=2, default=str)
    print('Results saved in folder:', os.path.abspath(outDir))

    try:
        import matplotlib.pyplot as plt
        c = [r['cost'] for r in history]; run = [min(c[:i + 1]) for i in range(len(c))]
        fig, ax = plt.subplots(figsize=(6.5, 4))
        ax.plot(range(1, len(c) + 1), c, '.', color='0.6', label='each design')
        ax.plot(range(1, len(c) + 1), run, '-', label='best so far')
        ax.set_xlabel('Evaluation'); ax.set_ylabel('Cost (%s)' % OPT['objective']); ax.grid(alpha=0.3); ax.legend()
        lo = min(run); ax.set_ylim(lo - 0.05*abs(lo) - 1e-3, max(x for x in c if x < 1e3) + 0.05*abs(lo) + 1e-3)
        fig.tight_layout(); fig.savefig(os.path.join(outDir, 'optimize_convergence.png'), dpi=150)
        if showPlot: plt.show()
    except Exception as e:
        print('Plotting skipped:', e)

#*********************************Main
if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Parallel Radia design scan / optimization (mpi4py)')
    ap.add_argument('mode', nargs='?', default='scan', choices=['scan', 'optimize'])
    ap.add_argument('--quick', action='store_true', help='coarse 3-period model to test the set-up')
    ap.add_argument('--no-plot', action='store_true', help='save plots but do not show them')
    ap.add_argument('--out', default='design_results', help='output folder')
    a = ap.parse_args()
    if a.quick:
        BASE.update(QUICK); OPT['fixed']['nPer'] = QUICK['nPer']
    if rank == 0 and not os.path.isdir(a.out): os.makedirs(a.out)
    if a.mode == 'scan': RunScan(a.out, not a.no_plot)
    else: RunOptimize(a.out, not a.no_plot)
