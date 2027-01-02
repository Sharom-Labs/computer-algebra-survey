"""Geometry, vector calculus, and mechanics. Grad, Div, Curl, Laplacian, ArcLength, ArcCurvature, FrenetSerretSystem, ArgMax,
GroebnerBasis, and DSolve are commands of Mathematica; the rest is written out from the definition."""
import area_files

HELP = r"""
survey$first[g_, x_] := Module[{n = Length[x]}, Table[(D[g[[k, i]], x[[j]]] + D[g[[k, j]], x[[i]]] - D[g[[i, j]], x[[k]]])/2, {k, n}, {i, n}, {j, n}]];
survey$second[g_, x_] := Simplify[Simplify[Inverse[g]] . survey$first[g, x]];
survey$riemann[g_, x_] := Module[{n = Length[x], G = survey$second[g, x]}, Simplify[Table[D[G[[a, b, d]], x[[c]]] - D[G[[a, b, c]], x[[d]]] + Sum[G[[a, c, e]] G[[e, b, d]] - G[[a, d, e]] G[[e, b, c]], {e, n}], {a, n}, {b, n}, {c, n}, {d, n}]]];
survey$ricci[g_, x_] := Simplify[TensorContract[survey$riemann[g, x], {{1, 3}}]];
survey$scalar[g_, x_] := Simplify[Tr[Simplify[Inverse[g]] . survey$ricci[g, x]]];
survey$einstein[g_, x_] := Module[{r = survey$ricci[g, x]}, Simplify[r - g Tr[Simplify[Inverse[g]] . r]/2]];
survey$kretschmann[g_, x_] := Module[{h = Simplify[Inverse[g]], r = survey$riemann[g, x], up}, up = Simplify[Transpose[h . Transpose[r, {2, 1, 3, 4}], {2, 1, 3, 4}]]; Simplify[Total[up Transpose[up, {3, 4, 1, 2}], 4]]];
survey$normal[r_, {u_, v_}] := Cross[D[r, u], D[r, v]];
survey$shape[r_, {u_, v_}] := Module[{n = Simplify[survey$normal[r, {u, v}]], a = D[r, u], b = D[r, v]}, n = n/Sqrt[Simplify[n . n]];
  Simplify[Inverse[{{a . a, a . b}, {a . b, b . b}}] . {{D[r, {u, 2}] . n, D[r, u, v] . n}, {D[r, u, v] . n, D[r, {v, 2}] . n}}]];
survey$accelerations[l_, q_, v_, t_] := Module[{a = Table[Unique[], Length[q]], total}, total[f_] := D[f, {q}] . v + D[f, {v}] . a + If[t === None, 0, D[f, t]];
  Simplify[a /. First[Solve[Thread[Map[total, D[l, {v}]] == D[l, {q}]], a]]]];
survey$hamiltonian[l_, q_, v_, p_] := Module[{s = Solve[Thread[D[l, {v}] == p], v, Reals]}, If[Head[s] === List && s =!= {}, Simplify[Normal[(p . v - l) /. Last[s]]], Hold[s]]];
survey$bracket[{a_, b_}, q_, p_] := Simplify[D[a, {q}] . D[b, {p}] - D[a, {p}] . D[b, {q}]];
survey$eliminate[equations_, t_, x_] := Module[{s, c, e}, e = TrigExpand[equations] /. {Sin[t] -> s, Cos[t] -> c}; If[! FreeQ[e, s | c], AppendTo[e, s^2 + c^2 - 1]];
  Times @@ GroebnerBasis[e, x, {t, s, c}] == 0];
survey$plane[p_, x_] := Module[{rules = CoefficientRules[#, x] & /@ p, high, k}, high = Select[Union[Flatten[rules[[All, All, 1]], 1]], Total[#] > 1 &];
  k = NullSpace[Table[Lookup[r, Key[m], 0], {m, high}, {r, rules}]]; If[Length[k] == 1, Expand[First[k] . p] == 0, Hold[k]]];
survey$tangent[f_, x_, p_] := Module[{h, near}, near = f /. Thread[x -> p + h (x - p)]; SelectFirst[Table[Simplify[D[near, {h, k}] /. h -> 0], {k, 0, 6}], # =!= 0 &] == 0];
survey$through[f_, x_, q_] := Module[{slope = D[f, {x}], places}, places = Solve[f == 0 && slope . (q - x) == 0, x, Reals];
  If[Head[places] === List, Simplify[Times @@ (((slope /. #) . (x - q)) & /@ places)] == 0, Hold[places]]];
"""
CHARTS = {"cartesian": "Cartesian", "cylindrical": "Cylindrical", "spherical": "Spherical"}
CURVATURES = {"christoffel": "second", "christoffel_first": "first", "ricci_scalar": "scalar"}


def given(job, s, *names):
    return ", ".join(job.w(s[n]) for n in names)


def flat(job, e):
    return job.w(["subtract", *e[1:]] if e[0] == "eq" else e)


def places(job, s, name):
    return "{" + ", ".join(f"{job.w(a)} -> {job.w(b)}" for a, b in zip(s["coordinates"][1:], s[name][1:])) + "}"


def span(job, s):
    return f"{{{job.names.there[s['variable']]}, {given(job, s, 'from', 'to')}}}"


def operator(job, s):
    command = {"gradient": "Grad", "divergence": "Div", "curl": "Curl", "laplacian": "Laplacian"}[s["operation"]]
    return f"Simplify[{command}[{given(job, s, 'of', 'coordinates')}, \"{CHARTS[s.get('system', 'cartesian')]}\"]]"


def surface(job, s):
    ranges, letters = s["ranges"][1:], "{" + ", ".join(job.w(r[1]) for r in s["ranges"][1:]) + "}"
    inside = f"({job.w(s['of'])} /. {places(job, s, 'surface')}) . survey$normal[{job.w(s['surface'])}, {letters}]" if "of" in s else f"Sqrt[Simplify[#.# &[survey$normal[{job.w(s['surface'])}, {letters}]]]]"
    return f"Integrate[Simplify[{inside}], {', '.join(job.w(r) for r in reversed(ranges))}]"


def unknown(job, s):
    return f"survey$u[{', '.join(map(job.w, s['coordinates'][1:]))}]"


def parameter(job, s):
    return next(job.names.there[x] for x in job.symbols if x not in s["coordinates"])


def absent(what, where):
    """An operation that Mathematica doesn't have: no name in its list of commands fits either."""
    def refuse(job, s):
        raise area_files.NotOffered(what, where)
    return refuse


CALLS = {
    "vector_potential": absent("the vector potential of a field", "https://reference.wolfram.com/language/guide/VectorAnalysis.html"),
    "parametrize": absent("rational parametrizations of curves and surfaces", "https://reference.wolfram.com/language/guide/AlgebraicTransformations.html"),
    "curvature": lambda job, s: f"Simplify[survey${CURVATURES.get(s['quantity'], s['quantity'])}[{given(job, s, 'metric', 'coordinates')}]]",
    "gradient": operator, "divergence": operator, "curl": operator, "laplacian": operator,
    "induced_metric": lambda job, s: f"Simplify[Transpose[D[{job.w(s['surface'])}, {{{job.w(s['coordinates'])}}}]] . {job.w(s['metric'])} . D[{job.w(s['surface'])}, {{{job.w(s['coordinates'])}}}]]",
    "lie_bracket": lambda job, s: f"With[{{f = {job.w(s['of'])}, x = {job.w(s['coordinates'])}}}, Simplify[D[f[[2]], {{x}}] . f[[1]] - D[f[[1]], {{x}}] . f[[2]]]]",
    "potential": lambda job, s: f"DSolve[Thread[Grad[{unknown(job, s)}, {job.w(s['coordinates'])}] == {job.w(s['of'])}], {unknown(job, s)}, {job.w(s['coordinates'])}]",
    "line_integral": lambda job, s: f"Integrate[Simplify[({job.w(s['of'])} /. {places(job, s, 'curve')}) . D[{job.w(s['curve'])}, {job.names.there[s['variable']]}]], {span(job, s)}]",
    "arc_length": lambda job, s: f"ArcLength[{job.w(s['curve'])}, {span(job, s)}]",
    "surface_integral": surface, "surface_area": surface,
    "curve_curvature": lambda job, s: f"Simplify[ArcCurvature[{job.w(s['curve'])}, {job.names.there[s['variable']]}]]",
    "curve_torsion": lambda job, s: f"Simplify[FrenetSerretSystem[{job.w(s['curve'])}, {job.names.there[s['variable']]}][[1, 2]]]",
    "frenet_frame": lambda job, s: f"Simplify[FrenetSerretSystem[{job.w(s['curve'])}, {job.names.there[s['variable']]}][[2]]]",
    "gaussian_curvature": lambda job, s: f"Simplify[Det[survey$shape[{given(job, s, 'surface', 'coordinates')}]]]",
    "mean_curvature": lambda job, s: f"Simplify[Tr[survey$shape[{given(job, s, 'surface', 'coordinates')}]]/2]",
    "envelope": lambda job, s: f"survey$eliminate[{{{job.w(s['of'])}, D[{job.w(s['of'])}, {job.names.there[s['variable']]}]}}, {job.names.there[s['variable']]}, {job.w(s['coordinates'])}]",
    "implicitize": lambda job, s: f"survey$eliminate[{job.w(s['coordinates'])} - {job.w(s['of'])}, {parameter(job, s)}, {job.w(s['coordinates'])}]",
    "plane_of_curve": lambda job, s: f"survey$plane[{{{', '.join(flat(job, e) for e in s['equations'][1:])}}}, {job.w(s['coordinates'])}]",
    "tangent": lambda job, s: f"survey$tangent[{flat(job, s['of'])}, {given(job, s, 'coordinates', 'at')}]",
    "tangent_from": lambda job, s: f"survey$through[{flat(job, s['of'])}, {given(job, s, 'coordinates', 'through')}]",
    "argmax": lambda job, s: f"ArgMax[{{{job.w(s['of'])}, {' && '.join(map(job.w, s['conditions'][1:]))}}}, {job.names.there[s['variable']]}]",
    "accelerations": lambda job, s: f"survey$accelerations[{given(job, s, 'of', 'positions', 'velocities')}, {job.names.there[s['variable']] if 'variable' in s else 'None'}]",
    "hamiltonian": lambda job, s: f"survey$hamiltonian[{given(job, s, 'of', 'positions', 'velocities', 'momenta')}]",
    "poisson_bracket": lambda job, s: f"survey$bracket[{given(job, s, 'of', 'positions', 'momenta')}]",
}


def potential(job, s, out):
    tree = out["tree"]
    if tree == ["List"]:
        return {"kind": "solutions", "cases": [{"solutions": [], "complete": True}]}
    if isinstance(tree, list) and tree[0] == "List" and len(tree) == 2:
        return {"kind": "value", "value": job.reader.read(tree[1][1][2])}
    return {"kind": "none", "why": f"unsolved: {out['text'][:200]}"}


def argmax(job, s, out):
    """ArgMax given back is no answer. None: read it as usual."""
    return {"kind": "none", "why": f"unsolved: {out['text'][:200]}"} if out["tree"][:1] == ["ArgMax"] else None


ANSWERS = {"potential": potential, "argmax": argmax}
