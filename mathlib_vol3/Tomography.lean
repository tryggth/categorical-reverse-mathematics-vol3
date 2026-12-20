/- Kernel Term Tomography (`Tomography.lean`): unused Vol3 structure projections + Classical.choice Skolem signatures. -/
import Lean
open Lean
namespace Tomography

structure TomoNodeSpec where
  id : String
  formalPkg : String
  stratum : String
  declNames : List String
  deriving Inhabited

private def isVol3 (s : String) : Bool := s.startsWith "HomotopyCRM.Vol3."
private def isVol3Body (s : String) : Bool :=
  s.startsWith "HomotopyCRM.Vol3." || s.startsWith "_private.HomotopyCRM.Vol3."
private def hasSub (s sub : String) : Bool := (s.splitOn sub).length > 1
private def peelMData : Expr → Expr | .mdata _ b => peelMData b | e => e

private def ppCompact : Nat → Expr → String
  | 0, _ => "…"
  | d + 1, e =>
    match peelMData e with
    | .bvar idx => s!"#{idx}"
    | .fvar fv => s!"fv({fv.name})"
    | .mvar _ => "?_"
    | .sort l => if l == Level.zero then "Prop" else "Type _"
    | .const n _ => n.toString
    | .lit (.natVal n) => toString n
    | .lit (.strVal s) => reprStr s
    | .proj _ i b => s!"({ppCompact d b}).{i}"
    | .lam n t b _ => s!"(fun {n} : {ppCompact d t} => {ppCompact d b})"
    | .forallE n t b _ =>
      if b.hasLooseBVar 0 then s!"(∀ {n} : {ppCompact d t}, {ppCompact d b})"
      else s!"({ppCompact d t} → {ppCompact d b})"
    | .letE n _ v b _ => s!"(let {n} := {ppCompact d v}; {ppCompact d b})"
    | .mdata _ b => ppCompact d b
    | appExpr@(.app _ _) =>
      let args := appExpr.getAppArgs
      let parts := (appExpr.getAppFn :: args.toList.take 4).map (ppCompact d)
      "(" ++ String.intercalate " " parts ++ (if args.size > 4 then " …" else "") ++ ")"

private def collectStructHyps (env : Environment) (e : Expr) :
    Array (String × Name × Array Name) := Id.run do
  let mut acc := #[]
  let mut cur := peelMData e
  while cur.isForall do
    match cur with
    | .forallE bn bt body _ =>
      if let some sName := (peelMData (peelMData bt).getAppFn).constName? then
        if isVol3 sName.toString && Lean.isStructure env sName then
          acc := acc.push (bn.toString, sName, Lean.getStructureFields env sName)
      cur := peelMData body
    | _ => break
  return acc

private structure ProjWalkState where
  visited : NameSet := {}
  pending : Array Name := #[]
  used : Array (Name × Name) := #[]
  steps : Nat := 0
  localSteps : Nat := 0

private def addUsed (sName fName : Name) : StateM ProjWalkState Unit :=
  modify fun st => let p := (sName, fName); if st.used.contains p then st else { st with used := st.used.push p }

private def casesKind? : Name → Option (Name × Bool)
  | .str p "casesOn" => some (p, true)
  | .str p "recOn" => some (p, true)
  | .str p "rec" => some (p, false)
  | _ => none

private partial def walkStructLocal (env : Environment) (cap : Nat) (e : Expr) :
    StateM ProjWalkState Unit := do
  let st ← get
  if st.localSteps >= cap then return
  set { st with steps := st.steps + 1, localSteps := st.localSteps + 1 }
  match e with
  | .proj sName idx inner =>
    if isVol3 sName.toString then
      if let some f := (Lean.getStructureFields env sName)[idx]? then addUsed sName f
    walkStructLocal env cap inner
  | .const cName _ =>
    if let some pi := env.getProjectionFnInfo? cName then
      if let some (.ctorInfo cv) := env.find? pi.ctorName then
        if isVol3 cv.induct.toString then
          if let some f := (Lean.getStructureFields env cv.induct)[pi.i]? then addUsed cv.induct f
    if isVol3Body cName.toString && !(← get).visited.contains cName then
      modify fun s => { s with visited := s.visited.insert cName, pending := s.pending.push cName }
  | .app .. =>
    let fn := peelMData e.getAppFn; let args := e.getAppArgs
    if let some cName := fn.constName? then
      if let some (sName, isCases) := casesKind? cName then
        if isVol3 sName.toString && Lean.isStructure env sName then
          if let some (.inductInfo iv) := env.find? sName then
            let fields := Lean.getStructureFields env sName
            let mIdx := if isCases then iv.numParams + 2 else iv.numParams + 1
            if let some minor := args[mIdx]? then
              let mut body := peelMData minor; let mut peeled := 0
              while peeled < fields.size && body.isLambda do
                match body with | .lam _ _ b _ => body := b; peeled := peeled + 1 | _ => break
              for i in [:fields.size] do
                if i >= peeled || body.hasLooseBVar (peeled - 1 - i) then addUsed sName fields[i]!
    for arg in args do walkStructLocal env cap arg
    walkStructLocal env cap fn
  | .lam _ t b _ | .forallE _ t b _ => walkStructLocal env cap t; walkStructLocal env cap b
  | .letE _ t v b _ =>
    walkStructLocal env cap t; walkStructLocal env cap v; walkStructLocal env cap b
  | .mdata _ b => walkStructLocal env cap b
  | _ => pure ()

private def runStructWalk (env : Environment) (root : Expr) : ProjWalkState :=
  let (_, init) := (walkStructLocal env 60000 root).run {}
  let act : StateM ProjWalkState Unit := do
    let mut idx := 0
    while idx < (← get).pending.size && (← get).steps < 250000 do
      let cName := (← get).pending[idx]!
      idx := idx + 1
      modify fun s => { s with localSteps := 0 }
      if let some v := (env.find? cName).bind ConstantInfo.value? then
        walkStructLocal env 15000 v
  (act.run init).2

private def choiceHeads : Array Name :=
  #[`Classical.choice, `Classical.choose, `Classical.indefiniteDescription, `Classical.propDecidable,
    `Classical.em, `Classical.byContradiction, `Quot.out, `Quotient.out, `zorn_subset_nonempty,
    `zorn_le_nonempty, `zorn_subset, `Ideal.exists_le_maximal, `Ideal.exists_maximal, `WellFounded.min]

private structure ChoiceWalkState where
  visited : NameSet := {}
  pending : Array (Name × String × Nat) := #[]
  sites : Array (String × String × String × String) := #[]
  steps : Nat := 0
  localSteps : Nat := 0

private def addSite (cs : String × String × String × String) : StateM ChoiceWalkState Unit :=
  modify fun s => if s.sites.contains cs then s else { s with sites := s.sites.push cs }

private partial def walkChoiceLocal (env : Environment) (rootDecl via : String)
    (extDepth cap : Nat) (e : Expr) : StateM ChoiceWalkState Unit := do
  let st ← get
  if st.localSteps >= cap then return
  set { st with steps := st.steps + 1, localSteps := st.localSteps + 1 }
  let stepConst := fun (cName : Name) (sig? : Option String) => do
    if choiceHeads.contains cName then
      addSite (rootDecl, cName.toString, via, sig?.getD cName.toString)
    else if !(← get).visited.contains cName then
      let vol3 := isVol3Body cName.toString
      if vol3 || extDepth > 0 then
        let nextVia := if via == "direct" then cName.toString else s!"{via} -> {cName}"
        let nextDepth := if vol3 then extDepth else extDepth - 1
        modify fun s =>
          { s with visited := s.visited.insert cName, pending := s.pending.push (cName, nextVia, nextDepth) }
  match e with
  | .app .. =>
    let fn := peelMData e.getAppFn; let args := e.getAppArgs
    if let some cName := fn.constName? then stepConst cName (args.back?.map (ppCompact 4))
    if !(fn.constName?.any choiceHeads.contains) then walkChoiceLocal env rootDecl via extDepth cap fn
    for arg in args do walkChoiceLocal env rootDecl via extDepth cap arg
  | .const cName _ => stepConst cName none
  | .lam _ t b _ | .forallE _ t b _ =>
    walkChoiceLocal env rootDecl via extDepth cap t; walkChoiceLocal env rootDecl via extDepth cap b
  | .letE _ t v b _ =>
    walkChoiceLocal env rootDecl via extDepth cap t; walkChoiceLocal env rootDecl via extDepth cap v
    walkChoiceLocal env rootDecl via extDepth cap b
  | .mdata _ b | .proj _ _ b => walkChoiceLocal env rootDecl via extDepth cap b
  | _ => pure ()

private def runChoiceWalk (env : Environment) (rootDecl : String) (root : Expr) : ChoiceWalkState :=
  let (_, init) := (walkChoiceLocal env rootDecl "direct" 3 12000 root).run {}
  let act : StateM ChoiceWalkState Unit := do
    let mut idx := 0
    while idx < (← get).pending.size && (← get).steps < 40000 do
      let (cName, via, depth) := (← get).pending[idx]!
      idx := idx + 1
      modify fun s => { s with localSteps := 0 }
      if let some v := (env.find? cName).bind ConstantInfo.value? then
        walkChoiceLocal env rootDecl via depth 4000 v
  (act.run init).2

private def classifyChoiceProfile (visited : List Name)
    (sites : Array (String × String × String × String)) : String :=
  let hasZorn := visited.any (fun n => let s := n.toString; hasSub s "zorn" || hasSub s "Zorn" || hasSub s "exists_le_maximal")
    || sites.any (fun (_, p, _, _) => hasSub p "zorn" || hasSub p "exists_le_maximal")
  let hasQuot := visited.any (fun n => n == `Quot.out || n == `Quotient.out)
    || sites.any (fun (_, p, _, _) => p == "Quot.out" || p == "Quotient.out")
  if hasZorn then "zorn_maximization" else if hasQuot then "quotient_section" else "boolean_em"

def analyzeNode (env : Environment) (spec : TomoNodeSpec) (actualAxioms : List String)
    (visitedConsts : List Name) : Json × Nat := Id.run do
  let mut projFindings : Array Json := #[]
  let mut choiceSites : Array (String × String × String × String) := #[]
  let hasChoice := actualAxioms.contains "Classical.choice"
  for declStr in spec.declNames do
    if let some ci := env.find? declStr.toName then
      if let .thmInfo tv := ci then
        let hyps := collectStructHyps env tv.type
        if !hyps.isEmpty then
          let pst := runStructWalk env tv.value
          for (bn, sName, fields) in hyps do
            let unused := fields.toList.filter fun f => !pst.used.contains (sName, f)
            if !unused.isEmpty then
              projFindings := projFindings.push (Json.mkObj [
                ("decl", Json.str declStr), ("binder", Json.str bn),
                ("struct_name", Json.str sName.toString),
                ("unused_fields", Json.arr (unused.toArray.map (Json.str ·.toString)))])
      if hasChoice then
        if let some val := ci.value? then
          let cst := runChoiceWalk env declStr val
          for s in cst.sites do if !choiceSites.contains s then choiceSites := choiceSites.push s
  let profile := if hasChoice then Json.str (classifyChoiceProfile visitedConsts choiceSites) else Json.null
  let sitesJson := choiceSites.map fun (d, p, v, w) => Json.mkObj [
    ("decl", Json.str d), ("primitive", Json.str p), ("via", Json.str v), ("witness_signature", Json.str w)]
  return (Json.mkObj [
    ("id", Json.str spec.id), ("stratum", Json.str spec.stratum),
    ("unused_structure_projections", Json.arr projFindings),
    ("choice_profile", profile), ("choice_skolem_signatures", Json.arr sitesJson)], projFindings.size)

def buildReportJson (nodeReports : Array Json) (totalUnused crimsonCount : Nat) : Json :=
  Json.mkObj [
    ("schema", Json.str "vol3.tomography_report.v1"), ("audited_mathlib_nodes", Json.num nodeReports.size),
    ("crimson_nodes", Json.num crimsonCount), ("total_unused_projection_findings", Json.num totalUnused),
    ("nodes", Json.arr nodeReports)]
end Tomography
