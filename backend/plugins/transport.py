"""Device geometry for transport: squares, current density, sheet resistance and resistivity with propagated uncertainty."""

from core import *
from process import num


def run(a, v, m, p):
    W = num(p, "width_nm", None, 1e-3, 1e9, "Channel width")
    L = num(p, "length_nm", None, 1e-3, 1e9, "Probe spacing")
    uW = num(p, "u_width_nm", 0, 0, 1e9, "Width uncertainty")
    uL = num(p, "u_length_nm", 0, 0, 1e9, "Length uncertainty")
    squares = L / W
    rel = np.hypot(uW / W, uL / L)
    stats = [result("Relative uncertainty of squares", 100 * rel, "%")]
    row = dict(width_nm=W, u_width_nm=uW, length_nm=L, u_length_nm=uL, squares=squares, u_squares=squares * rel)
    t = p.get("thickness_nm")
    I = p.get("current_uA")
    R = p.get("resistance_ohm")
    if t not in (None, ""):
        t = num(p, "thickness_nm", None, 1e-3, 1e7, "Film thickness")
        ut = num(p, "u_thickness_nm", 0, 0, 1e7, "Thickness uncertainty")
        row.update(thickness_nm=t, u_thickness_nm=ut)
    else:
        t = None
    if I not in (None, ""):
        I = num(p, "current_uA", None, 1e-9, 1e9, "Current")
        if t:
            # A/m²: µA → A is 1e-6, nm² → m² is 1e-18.
            J = I * 1e-6 / (W * t * 1e-18)
            uJ = J * np.hypot(uW / W, row["u_thickness_nm"] / t)
            row.update(current_uA=I, J_A_per_m2=J, u_J_A_per_m2=uJ)
            stats += [result("Current density", J / 1e10, "MA/cm²"), result("Current density uncertainty", uJ / 1e10, "MA/cm²")]
        else:
            row.update(current_uA=I, linear_current_density_A_per_m=I * 1e-6 / (W * 1e-9))
            stats.append(result("Current per width", I / (W * 1e-3), "µA/µm"))
    if R not in (None, ""):
        R = num(p, "resistance_ohm", None, 1e-9, 1e15, "Four-probe resistance")
        Rs = R / squares
        row.update(resistance_ohm=R, sheet_ohm_per_sq=Rs, u_sheet_ohm_per_sq=Rs * rel)
        stats += [result("Sheet resistance", Rs, "Ω/sq"), result("Sheet resistance uncertainty", Rs * rel, "Ω/sq")]
        if t:
            rho = Rs * t * 1e-7  # Ω·cm
            u = rho * np.hypot(rel, row["u_thickness_nm"] / t)
            row.update(resistivity_ohm_cm=rho, u_resistivity_ohm_cm=u)
            stats += [result("Resistivity", rho * 1e6, "µΩ·cm"), result("Resistivity uncertainty", u * 1e6, "µΩ·cm")]
    return result(
        "Squares between probes",
        squares,
        "",
        kind="transport",
        records=[row],
        stats=stats,
        method="Uniform rectangular channel between voltage probes, R = Rs·L/W, J = I/(W·t). Independent standard uncertainties in quadrature; geometry only, "
        "so resistance and current are taken as exact. Finite probe width, current crowding at arms, edge damage and non-uniform thickness are not included. "
        "Take W and L from calibrated width or distance measurements on the fabricated device, not from the design.",
    )
