#############################################################################
# RADIA Python Example: Gap Scan of a Hybrid Undulator, parallelised with mpi4py
# Based on RADIA_TestParallel01_mpi4py.py
# v 0.01b
#
# Each MPI process builds, relaxes and computes the field for its own subset
# of gaps (task parallelism). Radia itself runs serially inside each process,
# so rad.UtiMPI('in') is NOT called. Results are gathered on rank 0, printed,
# saved to text files and plotted.
#
# Run (MS-MPI):   mpiexec -n 8 python RADIA_TestParallel01b_mpi4py.py
# Also runs without mpiexec (single process).
# Best speed-up: number of processes <= number of gaps and <= physical cores.
#############################################################################

from __future__ import absolute_import, division, print_function #Py 2.*/3.* compatibility
import radia as rad
from math import *
import time
import os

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


#*********************************Undulator model and field for one gap
def CalcForGap(_gap, _par):
    """Build the undulator at gap _gap [mm], relax it and compute Bz along the axis.
    Returns a dict with the results. Clears Radia memory afterwards."""
    p = _par
    rad.UtiDelAll() #start from an empty Radia workspace for every gap

    #Materials have to be (re)created after rad.UtiDelAll()
    mp = rad.MatSatIsoTab(p['MvsH_T'])
    mm = rad.MatLin([0.05, 0.15], p['magBr'])

    grp = HybridUndCenPart(_gap=_gap, _gap_ofst=p['gapOffset'], _nper=p['nPer'], _air=p['air'],
                           _lp=p['lp'], _ch_p=p['chPole'], _np=p['npole'], _np_tip=p['npTip'], _mp=mp, _cp=p['cp'],
                           _lm=p['lm'], _ch_m_xz=p['chMagXZ'], _ch_m_yz=p['chMagYZ'], _ch_m_yz_r=p['chMagYZrat'],
                           _nm=p['nm'], _mm=mm, _cm=p['cm'])

    t0 = time.time()
    IM = rad.RlxPre(grp)
    resRlx = rad.RlxAuto(IM, p['rlxPrec'], p['rlxMaxIter'])
    tRlx = time.time() - t0

    t0 = time.time()
    per = p['per']; nPer = p['nPer']
    yMax = 0.7*nPer*per
    ny = int(1.4*nPer*p['nyPer']) + 1
    yStep = 2*yMax/(ny - 1)
    arY = [-yMax + iy*yStep for iy in range(ny)]
    Bz = rad.Fld(grp, 'bz', [[0, y, 0] for y in arY])
    Bz0 = rad.Fld(grp, 'bz', [0, 0, 0])
    tFld = time.time() - t0

    #Peak field: max |Bz| over the central part (excluding 2 periods at each end)
    yCen = max(per, (0.5*nPer - 2)*per)
    BzPeak = max(abs(b) for y, b in zip(arY, Bz) if abs(y) <= yCen)
    K = 0.0934*BzPeak*per #K = 0.934*B[T]*lambda_u[cm]

    rad.UtiDelAll()
    return {'gap': _gap, 'Bz0': Bz0, 'BzPeak': BzPeak, 'K': K, 'y': arY, 'Bz': Bz,
            'rlx': resRlx, 'tRlx': tRlx, 'tFld': tFld, 'rank': rank}

#*********************************All Calculations
if __name__=="__main__":

    #----- Gaps to compute [mm] (edit here) -----
    gapMin = 5.; gapMax = 20.; nGap = 16
    arGap = [gapMin + i*(gapMax - gapMin)/(nGap - 1) for i in range(nGap)] if nGap > 1 else [gapMin]

    outDir = 'gap_scan_results' #output folder (created next to this script)
    showPlot = True

    #----- General Undulator Parameters (as in RADIA_TestParallel01_mpi4py.py) -----
    per = 19.
    poleThickPer20 = 3.5
    poleWidth = 42.
    poleHeight = 14.
    lp = [poleWidth, poleThickPer20*per/20., poleHeight]
    air = 0.05
    npx = 6; npy = 6
    magWidth = 52.
    lmy = per/2 - lp[1] - 2*air

    #Pole Material: B [G] vs H [G] data from NEOMAX
    BvsH_G = [[0.,0],[0.5,5000],[1,10000],[1.5,13000],[2,15000],[3,16500],[4,17400],[6,18500],[8,19250],[10,19800],
              [12,20250],[14,20600],[16,20900],[18,21120],[20,21250],[25,21450],[30,21590],[40,21850],[50,22000],
              [70,22170],[100,22300],[200,22500],[300,22650],[500,23000],[1000,23900],[2000,24900]]

    par = {
        'per': per, 'nPer': 15, 'gapOffset': 0., 'air': air,
        'lp': lp, 'chPole': 0.1,
        'npole': [npx, npy, [12, 0.18]],  #Pole Subdivision Params
        'npTip': [npx, npy, 1],           #Pole Tip Subdivision Params
        'cp': [1., 0., 1.],               #Pole Color
        'lm': [magWidth, lmy, 27],
        'nm': [3, 2, [6, 1./3.]],         #Magnet Subdivision Params
        'cm': [0., 1., 1.],               #Magnet Color
        'chMagXZ': 3., 'chMagYZ': 0.05, 'chMagYZrat': sqrt(3.),
        'MvsH_T': [[BvsH_G[i][0]*1.e-04, (BvsH_G[i][1] - BvsH_G[i][0])*1.e-04] for i in range(len(BvsH_G))],
        'magBr': 1.24,                    #Remanent Magnetization [T]
        'rlxPrec': 0.001, 'rlxMaxIter': 5000,
        'nyPer': 50,                      #field points per period along the axis
    }

    if rank == 0:
        print('Gap scan of hybrid undulator: %d gaps from %.2f to %.2f mm on %d MPI process(es)' % (len(arGap), arGap[0], arGap[-1], nProc))
        print('')

    #----- Distribute gaps round-robin over processes and compute -----
    tStart = time.time()
    myRes = []
    for iGap in range(rank, len(arGap), nProc):
        g = arGap[iGap]
        r = CalcForGap(g, par)
        myRes.append(r)
        print('  rank %2d: gap=%6.2f mm  Bpeak=%.4f T  K=%.3f  (relax %.1f s, field %.1f s, rlx res %s)' %
              (rank, g, r['BzPeak'], r['K'], r['tRlx'], r['tFld'], str(r['rlx'])), flush=True)

    #----- Gather all results on rank 0 -----
    if comMPI is not None and nProc > 1:
        allRes = comMPI.gather(myRes, root=0)
    else:
        allRes = [myRes]

    if rank == 0:
        res = sorted([r for lst in allRes for r in lst], key=lambda r: r['gap'])
        tTot = time.time() - tStart

        print('')
        print('   Gap [mm]   Bz(0) [T]   Bpeak [T]       K')
        for r in res:
            print('  %8.3f  %10.5f  %10.5f  %7.3f' % (r['gap'], r['Bz0'], r['BzPeak'], r['K']))
        print('')
        print('Total wall time: %.1f s with %d process(es)' % (tTot, nProc))

        #----- Save results -----
        if not os.path.isdir(outDir): os.makedirs(outDir)
        with open(os.path.join(outDir, 'gap_scan_summary.txt'), 'w') as f:
            f.write('#gap[mm]\tBz0[T]\tBpeak[T]\tK\n')
            for r in res:
                f.write('%.6g\t%.8g\t%.8g\t%.6g\n' % (r['gap'], r['Bz0'], r['BzPeak'], r['K']))
        with open(os.path.join(outDir, 'gap_scan_Bz_vs_y.txt'), 'w') as f:
            f.write('#y[mm]\t' + '\t'.join('Bz[T]_gap=%.3g' % r['gap'] for r in res) + '\n')
            for i in range(len(res[0]['y'])):
                f.write('%.6g\t' % res[0]['y'][i] + '\t'.join('%.8g' % r['Bz'][i] for r in res) + '\n')
        print('Results saved in folder:', os.path.abspath(outDir))

        #----- Plot -----
        try:
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
            for r in res:
                ax[0].plot([y*1e-3 for y in r['y']], r['Bz'], lw=0.8, label='%.1f mm' % r['gap'])
            ax[0].set_xlabel('Longitudinal Position [m]'); ax[0].set_ylabel('Bz [T]')
            ax[0].set_title('Vertical Magnetic Field vs Gap')
            if len(res) <= 12: ax[0].legend(fontsize=7)

            gaps = [r['gap'] for r in res]
            ax[1].plot(gaps, [r['BzPeak'] for r in res], 'o-', label='Bpeak')
            ax[1].set_xlabel('Gap [mm]'); ax[1].set_ylabel('Peak Bz [T]'); ax[1].grid(alpha=0.3)
            kCoef = 0.0934*per #K = kCoef*B, shown as a second scale on the right
            ax2 = ax[1].secondary_yaxis('right', functions=(lambda b: kCoef*b, lambda k: k/kCoef))
            ax2.set_ylabel('K')
            ax[1].set_title('Peak Field and K vs Gap (period %.1f mm)' % per)
            fig.tight_layout()
            fig.savefig(os.path.join(outDir, 'gap_scan.png'), dpi=150)
            if showPlot: plt.show()
        except Exception as e:
            print('Plotting skipped:', e)