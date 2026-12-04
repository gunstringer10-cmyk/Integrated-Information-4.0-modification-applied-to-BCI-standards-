import numpy as np
import moabb
from moabb.datasets import Wang2016
import mne
import openneuro
import scipy.io
from scipy import integrate
import math 
import itertools
import random
import pyphi 
from numpy.random import default_rng
pyphi.config.progress_bars = False
substrate=pyphi.examples.iit4_2023_fig1a_substrate()
print(substrate)
print(np.asarray(substrate.tpm))
substrate.cm  
system = pyphi.System(substrate, (0, 1, 1), subset=(0, 1))
print(system)
print(vars(system).keys())
cm = system.cause_marginal
print("Внутри коробки:", dir(cm))

col_a = pyphi.convert.to_2dimensional(np.asarray(cm.factor(0))[..., 1])
col_b = pyphi.convert.to_2dimensional(np.asarray(cm.factor(1))[..., 1])
cause_2d = np.column_stack([col_a, col_b])

effect_2d = np.asarray(system.effect_marginal)[4:, :2]

print("Cause TPM (4x2):\n", cause_2d)
print("\nEffect TPM (4x2):\n", effect_2d)

path_vhdr=r"C:\Users\gunst\OneDrive\Рабочий стол\ecog_data\sub-jh101\ses-presurgery\ieeg\sub-jh101_ses-presurgery_task-ictal_acq-ecog_run-01_ieeg.vhdr"
raw_ieeg=mne.io.read_raw(path_vhdr, preload=True, verbose=False)
fs_ieeg=float(raw_ieeg.info["sfreq"])
data_ieeg=raw_ieeg[0,:int(fs_ieeg*10)]  
signal_ieeg=data_ieeg[0][0]

c_4x4=pyphi.convert.state_by_node2state_by_state(cause_2d)
e_4x4=pyphi.convert.state_by_node2state_by_state(effect_2d)
print('e_4x4= =', e_4x4)
baseline_tpm_node=pyphi.convert.state_by_state2state_by_node(e_4x4)
baseline_substrate=pyphi.Substrate(baseline_tpm_node)
current_state=(0, 0)
baseline_analysis = pyphi.analyze(baseline_substrate, current_state)
phi_ideal=baseline_analysis.big_phi
M_chaos=np.full((4,4),0.25)
dataset=Wang2016()
data=dataset.get_data(subjects=[2])
raw=data[2]['0']['0']
signal_eeg=raw.get_data()[0]
y=np.abs(np.fft.rfft(signal_eeg))
print('y= ', y)
idx=np.argmax(y[10:100])+10
print('idx= ', idx)
noise=np.sum(y[idx-5 : idx])+np.sum(y[idx+1 : idx+6])
SNR=20*np.log10(y[idx]/noise)
print('SNR= ', SNR)
error=1/(1+10**(SNR/10))
M_noisy=(1-error)*e_4x4+error*M_chaos
print('Noise= ', M_noisy)
def get_hardware_params(chip_type):
    params={}
    params['n_channels']=int(input('channels number= '))
    params['V_rms']=float(input('noise voltage= '))*1e-6
    I_avdd_total=float(input('I avdd (mA) = '))
    I_dvdd_total=float(input('I dvdd (mA) = '))
    I_avdd_per_ch=(I_avdd_total/params['n_channels'])*1e-3
    I_dvdd_per_ch=(I_dvdd_total/params['n_channels'])*1e-3
    params['I_tot']=I_avdd_per_ch + I_dvdd_per_ch
    params['T']=float(input('absolute temperature= '))+273.15
    params['bandswidth']=float(input('bandswidth= '))
    params['V_dd']=float(input('V_dd= '))
    return params
noninv_params = get_hardware_params("Non-invasive")
inv_params = get_hardware_params("Invasive")

def run(name, signal, fs, target_freq, V_rms, bandswidth, e_4x4, M_chaos, current_state=(0,0)):
    V_rms_uV=V_rms*1e6 
    signal_uV=signal*1e6
    N=len(signal_uV)
    freqs=np.fft.rfftfreq(N, d=1.0 / fs)
    idx=np.argmin(np.abs(freqs - target_freq))
    y_uV=np.abs(np.fft.rfft(signal_uV))*(2.0/N)
    noise_uV=np.sum(y_uV[idx-5 : idx])+np.sum(y_uV[idx+1 : idx+6])
    noise_total=np.sqrt(noise_uV**2+V_rms_uV**2)
    SNR_total=20*np.log10(y_uV[idx]/noise_total)
    print('SNR_total= ', SNR_total)
    error_new=1/(1+10**(SNR_total/10))
    M_noisy_new=(1-error_new)*e_4x4+error_new*M_chaos
    print('M_noisy_new= ', M_noisy_new)
    SNR_linear=10**(SNR_total / 10)
    channel_capacity=bandswidth*np.log2(1+SNR_linear)
    print('channel_capacity= ', channel_capacity)
    P_joint=M_noisy_new*0.25
    print('P_joint= ', P_joint)
    H_xy=-np.sum(P_joint*np.log2(P_joint))
    print('H_xy= ', H_xy)
    H_y=-np.sum(P_joint*np.log2(np.sum(P_joint, axis=0)))
    print('H_y= ', H_y)
    H_x=-np.sum(P_joint*np.log2(np.sum(P_joint, axis=1)))
    print('H_x= ', H_x)
    H_conditional=H_xy-H_y
    print('H_conditional= ', H_conditional)
    conditional_probability=P_joint/(np.sum(P_joint, axis=1, keepdims=True))
    print('conditional_probability= ', conditional_probability)
    C_shannon = H_x - H_conditional
    print('C_shannon', C_shannon)
    n_nodes=2
    n_states=2**n_nodes
    tpm_state_by_node=np.zeros((n_states, n_nodes), dtype=float)
    for next_state in range(n_states):
        for k_bit in range(n_nodes):
            if(next_state>>k_bit) & 1:
                tpm_state_by_node[:,k_bit]+=M_noisy_new[:,next_state]
    tpm_bci=pyphi.convert.state_by_state2state_by_node(M_noisy_new)
    substrate=pyphi.Substrate(tpm_bci)
    current_state=(0,0)
    analysis=pyphi.analyze(substrate,current_state)
    print('System phi= ', analysis.phi)
    print('Big Phi= ', analysis.big_phi)
    return {"Big_phi": analysis.big_phi}
for name, p in [("Non-invasive", noninv_params), ("Invasive", inv_params)]:
    k=1.38*1e-23
    q=1.60218*1e-19
    U_t = p['T'] * k / q
    NEF = p['V_rms']*np.sqrt((2*p['I_tot'])/(np.pi*U_t*4*k*p['T']*p['bandswidth']))
    PEF = NEF**2 * p['V_dd']
    efficiency=PEF
    print('PEF= ', efficiency)
    if name == "Non-invasive":
        sig = signal_eeg 
        fs_val = 250
        target = 12
    else:
        sig = signal_ieeg
        fs_val = fs_ieeg
        target = 60
    result = run(
        name=name, 
        signal=sig, 
        fs=fs_val, 
        target_freq=target, 
        V_rms=p['V_rms'], 
        bandswidth=p['bandswidth'], 
        e_4x4=e_4x4, 
        M_chaos=M_chaos)
    print('result= ', result)
    print('Big Phi (Ideal) = ', phi_ideal)
