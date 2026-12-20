/-
Audit compiled `HomotopyCRM` (Vol III) kernel environment for axioms, Four-Color Stratum,
forbidden trust/axiom/opaque constants, Hidden-Edge Gate, Kernel Term Tomography, and
Gate R2 (mandatory `_inhabited` premise-inhabitation witnesses on Cohort I formal nodes).
-/
import Lean
import HomotopyCRM
import Tomography

open Lean

namespace AuditEnv

structure AuditNodeSpec where
  id : String
  kind : String := ""
  formalPkg : String
  stratum : String
  declNames : List String
  expectedAxioms : List String
  allowedAncestors : List String
  inhabitationDecls : List String := []
  deriving Inhabited

private def parseStringList (j : Json) : Except String (List String) := do
  let arr ← j.getArr?
  let xs ← arr.mapM Json.getStr?
  return xs.toList

private def parseOptStringList (j : Json) (k : String) : Except String (List String) :=
  match j.getObjVal? k with
  | .ok v => parseStringList v
  | .error _ => .ok []

private def parseOptStr (j : Json) (k : String) : String :=
  match j.getObjVal? k with
  | .ok v => match v.getStr? with | .ok s => s | .error _ => ""
  | .error _ => ""

instance : FromJson AuditNodeSpec where
  fromJson? j := do
    let id ← (← j.getObjVal? "id").getStr?
    let kind := parseOptStr j "kind"
    let formalPkg ← (← j.getObjVal? "formal_pkg").getStr?
    let stratum ← (← j.getObjVal? "stratum").getStr?
    let declNames ← parseStringList (← j.getObjVal? "decl_names")
    let expectedAxioms ← parseStringList (← j.getObjVal? "expected_axioms")
    let allowedAncestors ← parseStringList (← j.getObjVal? "allowed_ancestors")
    let inhabitationDecls ← parseOptStringList j "inhabitation_decls"
    return {
      id := id, kind := kind, formalPkg := formalPkg, stratum := stratum,
      declNames := declNames, expectedAxioms := expectedAxioms,
      allowedAncestors := allowedAncestors, inhabitationDecls := inhabitationDecls
    }

private def insertUniqueSorted (xs : List String) (x : String) : List String :=
  if xs.contains x then xs else (x :: xs).mergeSort (· ≤ ·)

private def mergeUniqueSorted (xs ys : List String) : List String :=
  ys.foldl insertUniqueSorted (xs.mergeSort (· ≤ ·))

private def isForbiddenAxiom (ax : String) : Bool :=
  ax == "sorryAx" || ax == "Lean.ofReduceBool" || ax == "Lean.trustCompiler"

private def isAllowedStandardAxiom (ax : String) : Bool :=
  ax == "Quot.sound" || ax == "propext" || ax == "Classical.choice"

private def isCohortIKind (k : String) : Bool :=
  k == "theorem" || k == "proposition" || k == "counterexample" || k == "lemma" || k == "corollary"

private def assignStratum (axs : List String) : String :=
  if axs.contains "Classical.choice" then "crimson"
  else if axs.isEmpty then "emerald"
  else "amber"

private def findOwner? (declOwners : Array (String × String)) (constStr : String) :
    Option String := Id.run do
  let mut bestLen : Nat := 0
  let mut bestOwner : Option String := none
  for (declStr, ownerId) in declOwners do
    let matchesDecl := constStr == declStr || constStr.startsWith (declStr ++ ".")
    if matchesDecl && declStr.length > bestLen then
      bestLen := declStr.length
      bestOwner := some ownerId
  return bestOwner

private def isVol3Const (s : String) : Bool :=
  s.startsWith "HomotopyCRM.Vol3."

private def collectDirectUsed (env : Environment) (ci : ConstantInfo) : NameSet := Id.run do
  let mut used := ci.getUsedConstantsAsSet
  match ci with
  | .inductInfo iv =>
    for ctor in iv.ctors do
      used := used.insert ctor
      if let some cci := env.find? ctor then
        used := used ++ cci.getUsedConstantsAsSet
  | _ => pure ()
  return used

private def jsonStrArray (xs : List String) : Json :=
  Json.arr (xs.toArray.map Json.str)

private def isBareTrivialType (e : Expr) : Bool :=
  match e.consumeMData with
  | .const n _ =>
    let s := n.toString
    s == "True" || s == "Bool" || s == "Nat" || s == "Int" || s == "Unit" || s == "PUnit"
  | _ => false

unsafe def runAudit (manifestPath : System.FilePath) (tomoOut? : Option System.FilePath) :
    IO UInt32 := do
  unless ← manifestPath.pathExists do
    IO.eprintln s!"audit_env error: manifest not found: {manifestPath}"
    return 1
  let raw ← IO.FS.readFile manifestPath
  let j ← match Json.parse raw with
    | .ok v => pure v
    | .error e => IO.eprintln s!"audit_env JSON parse error: {e}"; return 1
  let nodesJson ← match j.getObjVal? "nodes" >>= (·.getArr?) with
    | .ok arr => pure arr
    | .error e => IO.eprintln s!"audit_env manifest missing 'nodes' array: {e}"; return 1
  let mut specs : Array AuditNodeSpec := #[]
  for item in nodesJson do
    match fromJson? (α := AuditNodeSpec) item with
    | .ok spec => specs := specs.push spec
    | .error e => IO.eprintln s!"audit_env node spec decode error: {e}"; return 1
  initSearchPath (← findSysroot)
  enableInitializersExecution
  let env ← importModules #[{ module := `HomotopyCRM }] {}
  let mut declOwners : Array (String × String) := #[]
  for spec in specs do
    for d in spec.declNames do
      declOwners := declOwners.push (d, spec.id)
  let mut allOk := true
  let mut gateR2Ok := true
  let mut inhChecked : Nat := 0
  let mut nodeReports : Array Json := #[]
  let mut tomoReports : Array Json := #[]
  let mut totalUnusedProjs : Nat := 0
  let mut crimsonCount : Nat := 0
  let mut globalErrors : Array String := #[]
  for spec in specs do
    let mut nodeErrors : Array String := #[]
    let mut actualAxioms : List String := []
    let mut visitedUnion : NameSet := {}
    let mut checkedDecls : Nat := 0
    let mut nodeR2Ok := true
    let expectedSorted := spec.expectedAxioms.foldl insertUniqueSorted []
    for declStr in spec.declNames do
      let declName := declStr.toName
      match env.find? declName with
      | none => nodeErrors := nodeErrors.push s!"MISSING_DECL: {declStr}"
      | some ci =>
        checkedDecls := checkedDecls + 1
        match ci with
        | .axiomInfo _ => nodeErrors := nodeErrors.push s!"FORBIDDEN_AXIOM_DECL: {declStr}"
        | .opaqueInfo _ => nodeErrors := nodeErrors.push s!"FORBIDDEN_OPAQUE_DECL: {declStr}"
        | _ => pure ()
        if ci.type.hasSorry || (ci.value?.map (·.hasSorry)).getD false then
          nodeErrors := nodeErrors.push s!"SORRY_IN_EXPR: {declStr}"
        let (_, st) := ((Lean.CollectAxioms.collect declName).run env).run {}
        visitedUnion := visitedUnion ++ st.visited
        for axName in st.axioms do
          let axStr := axName.toString
          if isForbiddenAxiom axStr then
            nodeErrors := nodeErrors.push s!"FORBIDDEN_AXIOM: {declStr} uses {axStr}"
          else if !isAllowedStandardAxiom axStr then
            nodeErrors := nodeErrors.push s!"UNEXPECTED_CUSTOM_AXIOM: {declStr} uses {axStr}"
          actualAxioms := insertUniqueSorted actualAxioms axStr
        for vName in st.visited.toList do
          let vStr := vName.toString
          if isVol3Const vStr then
            match env.find? vName with
            | some (.axiomInfo _) => nodeErrors := nodeErrors.push s!"TRANSITIVE_AXIOM: {declStr} -> {vStr}"
            | some (.opaqueInfo _) => nodeErrors := nodeErrors.push s!"TRANSITIVE_OPAQUE: {declStr} -> {vStr}"
            | _ => pure ()
        let usedDirect := collectDirectUsed env ci
        let allVol3Refs := mergeUniqueSorted
          (usedDirect.toList.map Name.toString |>.filter isVol3Const)
          (st.visited.toList.map Name.toString |>.filter isVol3Const)
        for uStr in allVol3Refs do
          match findOwner? declOwners uStr with
          | none => nodeErrors := nodeErrors.push s!"UNREGISTERED_VOL3_CONST: {declStr} uses {uStr}"
          | some ownerId =>
            if !spec.allowedAncestors.contains ownerId then
              nodeErrors := nodeErrors.push s!"HIDDEN_EDGE: {declStr} (node {spec.id}) uses {uStr} owned by {ownerId} outside lean_dep cone"
    -- Gate R2: Mandatory Σ₁ Premise-Inhabitation Witness on Cohort I formal nodes
    if spec.formalPkg == "mathlib_vol3" && isCohortIKind spec.kind then
      let primaryDecls := spec.declNames.filter (!spec.inhabitationDecls.contains ·)
      if spec.inhabitationDecls.isEmpty then
        nodeR2Ok := false
        nodeErrors := nodeErrors.push s!"GATE_R2_EMPTY_INHABITATION_DECLS: Cohort I node {spec.id} lacks _inhabited witness"
      for inhStr in spec.inhabitationDecls do
        inhChecked := inhChecked + 1
        if !inhStr.endsWith "_inhabited" then
          nodeR2Ok := false
          nodeErrors := nodeErrors.push s!"GATE_R2_BAD_INHABITATION_NAME: {inhStr} must end with _inhabited"
        if !spec.declNames.contains inhStr then
          nodeR2Ok := false
          nodeErrors := nodeErrors.push s!"GATE_R2_UNOWNED_INHABITATION_DECL: {inhStr} not in decl_names"
        match env.find? inhStr.toName with
        | none =>
          nodeR2Ok := false
          nodeErrors := nodeErrors.push s!"GATE_R2_MISSING_INHABITATION_DECL: {inhStr}"
        | some ici =>
          match ici with
          | .axiomInfo _ | .opaqueInfo _ =>
            nodeR2Ok := false
            nodeErrors := nodeErrors.push s!"GATE_R2_FORBIDDEN_INHABITATION_KIND: {inhStr}"
          | _ => pure ()
          if ici.type.hasSorry || (ici.value?.map (·.hasSorry)).getD false then
            nodeR2Ok := false
            nodeErrors := nodeErrors.push s!"GATE_R2_SORRY_IN_INHABITATION: {inhStr}"
          let usedTy := ici.type.getUsedConstants
          if isBareTrivialType ici.type then
            nodeR2Ok := false
            nodeErrors := nodeErrors.push s!"GATE_R2_TRIVIAL_WITNESS: {inhStr} has bare trivial type"
          if usedTy.any (fun c => c == `Empty || c == `PEmpty) then
            nodeR2Ok := false
            nodeErrors := nodeErrors.push s!"GATE_R2_TRIVIAL_WITNESS: {inhStr} type mentions Empty/PEmpty"
          if !(usedTy.any (fun c => primaryDecls.contains c.toString)) then
            nodeR2Ok := false
            nodeErrors := nodeErrors.push s!"GATE_R2_TRIVIAL_WITNESS: {inhStr} type does not mention any primary declaration of {spec.id}"
          let (_, ist) := ((Lean.CollectAxioms.collect inhStr.toName).run env).run {}
          for axName in ist.axioms do
            let axStr := axName.toString
            if isForbiddenAxiom axStr || !expectedSorted.contains axStr then
              nodeR2Ok := false
              nodeErrors := nodeErrors.push s!"GATE_R2_INHABITATION_AXIOM_MISMATCH: {inhStr} uses {axStr}"
    if !nodeR2Ok then gateR2Ok := false
    if actualAxioms != expectedSorted then
      nodeErrors := nodeErrors.push s!"AXIOM_MISMATCH: expected={expectedSorted} actual={actualAxioms}"
    let computedStratum := assignStratum actualAxioms
    if computedStratum != spec.stratum then
      nodeErrors := nodeErrors.push s!"STRATUM_MISMATCH: expected={spec.stratum} computed={computedStratum}"
    if spec.formalPkg == "mathlib_vol3" then
      let (tJson, uCount) := Tomography.analyzeNode env
        { id := spec.id, formalPkg := spec.formalPkg, stratum := computedStratum, declNames := spec.declNames }
        actualAxioms visitedUnion.toList
      tomoReports := tomoReports.push tJson
      totalUnusedProjs := totalUnusedProjs + uCount
      if actualAxioms.contains "Classical.choice" then crimsonCount := crimsonCount + 1
    if !nodeErrors.isEmpty then
      allOk := false
      for err in nodeErrors do globalErrors := globalErrors.push s!"[{spec.id}] {err}"
    nodeReports := nodeReports.push (Json.mkObj [
      ("id", Json.str spec.id), ("kind", Json.str spec.kind),
      ("formal_pkg", Json.str spec.formalPkg),
      ("declared_stratum", Json.str spec.stratum), ("computed_stratum", Json.str computedStratum),
      ("expected_axioms", jsonStrArray expectedSorted), ("actual_axioms", jsonStrArray actualAxioms),
      ("inhabitation_decls", jsonStrArray spec.inhabitationDecls),
      ("gate_r2_ok", Json.bool nodeR2Ok),
      ("checked_decls", Json.num checkedDecls), ("passed", Json.bool nodeErrors.isEmpty),
      ("errors", jsonStrArray nodeErrors.toList)
    ])
  let report := Json.mkObj [
    ("ok", Json.bool allOk), ("gate_r2_ok", Json.bool gateR2Ok),
    ("inhabitation_decls_checked", Json.num inhChecked),
    ("audited_nodes", Json.num specs.size),
    ("nodes", Json.arr nodeReports), ("errors", jsonStrArray globalErrors.toList)
  ]
  let tomoJson := Tomography.buildReportJson tomoReports totalUnusedProjs crimsonCount
  let defaultTomo? : Option System.FilePath :=
    match manifestPath.parent.bind (·.parent) with
    | some root => some (root / "logs" / "tomography_report.json")
    | none => none
  match tomoOut? with
  | some p =>
    if let some par := p.parent then IO.FS.createDirAll par
    IO.FS.writeFile p (Json.pretty tomoJson ++ "\n")
  | none =>
    if let some p := defaultTomo? then
      if let some par := p.parent then
        if ← par.pathExists then IO.FS.writeFile p (Json.pretty tomoJson ++ "\n")
  IO.println (Json.pretty report)
  return if allOk then 0 else 1

end AuditEnv

unsafe def main (args : List String) : IO UInt32 := do
  match args with
  | [manifestPath] => AuditEnv.runAudit manifestPath none
  | [manifestPath, "--tomography", outPath] => AuditEnv.runAudit manifestPath (some outPath)
  | _ =>
    IO.eprintln "Usage: audit_env <audit_nodes_manifest.json> [--tomography <report.json>]"
    return 1
