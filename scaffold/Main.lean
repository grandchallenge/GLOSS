import Gloss

open Lean

private def usage : String :=
  "GLOSS Formal-to-Natural Semantic Compiler (Lean v4.32.0)\n" ++
  "Usage:\n" ++
  "  lake exe gloss --help\n" ++
  "  lake exe gloss --toolchain\n" ++
  "  lake exe gloss extract --module <Mod1,Mod2> --declaration <Name> [--profile <Profile>] [--commit <SHA>] [--output <Path>]\n" ++
  "  lake exe gloss extract-source --file <LeanFile> --declaration <Name> [--profile <Profile>] [--commit <SHA>] [--output <Path>]\n" ++
  "  lake exe gloss batch --module <Mod1,Mod2> --manifest <DeclListFile> --output <JsonlPath> [--profile <Profile>] [--commit <SHA>]\n" ++
  "  lake exe gloss render --input <IRJsonPath> [--mode <canonical|spoken>] [--format <json|text>] [--verbosity <standard|compact|expanded|debug>] [--disallow-partial] [--output <Path>]\n" ++
  "  lake exe gloss trace-source --file <LeanFile> --declaration <Name> [--output <Path>]"

private partial def parseFlags (args : List String) (acc : Std.HashMap String String := ∅) :
    Except String (Std.HashMap String String) :=
  match args with
  | [] => .ok acc
  | "--no-network" :: rest => parseFlags rest (acc.insert "no-network" "true")
  | "--deterministic" :: rest => parseFlags rest (acc.insert "deterministic" "true")
  | "--include-value" :: rest => parseFlags rest (acc.insert "include-value" "true")
  | "--disallow-partial" :: "true" :: rest => parseFlags rest (acc.insert "disallow-partial" "true")
  | "--disallow-partial" :: "false" :: rest => parseFlags rest (acc.insert "disallow-partial" "false")
  | "--disallow-partial" :: rest => parseFlags rest (acc.insert "disallow-partial" "true")
  | flag :: val :: rest =>
    if flag.startsWith "--" then
      parseFlags rest (acc.insert (flag.drop 2).toString val)
    else
      .error s!"Unexpected positional argument '{flag}'"
  | [flag] => .error s!"Flag '{flag}' requires a value"

private def parseName (s : String) : Name :=
  (s.splitOn ".").foldl (fun acc part => Name.mkStr acc part) Name.anonymous

private def parseModules (csv : String) : Array Name :=
  (csv.splitOn ",").map Gloss.Compat.trimStr |>.filter (fun s => !s.isEmpty) |>.map parseName |>.toArray

private def validProfile (p : String) : Bool :=
  p == "surface_preserving" || p == "logical_core" ||
  p == "mathematical_standard" || p == "backtranslation_strict"

unsafe def main (args : List String) : IO UInt32 := do
  match args with
  | [] | ["--help"] | ["-h"] =>
    IO.println usage
    pure 0
  | ["--toolchain"] =>
    let info := Json.mkObj [
      ("schema_version", Json.str Gloss.schemaVersion),
      ("package_version", Json.str Gloss.packageVersion),
      ("supported_lean_version", Json.str Gloss.supportedLeanVersion),
      ("supported_mathlib_version", Json.str Gloss.supportedMathlibVersion)
    ]
    IO.println (Gloss.Json.renderCanonical info)
    pure 0
  | cmd :: rest =>
    match parseFlags rest with
    | .error msg =>
      IO.eprintln s!"E200_INVALID_CLI_ARGS: {msg}"
      pure 2
    | .ok flags =>
      let profile := flags.getD "profile" "surface_preserving"
      if !validProfile profile then
        IO.eprintln s!"E201_INVALID_PROFILE: Unsupported normalization profile '{profile}'."
        return 2
      let commit := flags.getD "commit" "local"
      let includeVal := (flags.getD "include-value" "false") == "true"
      let cfg : Gloss.ExtractionConfig := {
        normalizationProfile := "surface_preserving"
        includeDefinitionValue := includeVal
        projectCommit := commit
        extractorCommit := commit
      }

      if cmd == "extract" then
        let some modCsv := flags.get? "module" | do
          IO.eprintln "E200_MISSING_FLAG: --module is required for extract"
          return 2
        let some declStr := flags.get? "declaration" | do
          IO.eprintln "E200_MISSING_FLAG: --declaration is required for extract"
          return 2
        let mods := parseModules modCsv
        let declName := parseName declStr
        try
          let env ← Gloss.Compat.loadEnvironment mods
          let res ← Gloss.Compat.runMetaInEnv env "<imported>" (Gloss.extractDeclaration env declName cfg)
          match res with
          | .error diag =>
            IO.eprintln s!"{diag.code}: {diag.message}"
            return 3
          | .ok rawIr =>
            let ir := Gloss.normalize rawIr { profile := profile }
            let jsonOut := Gloss.IR.toCanonicalJsonString ir
            match flags.get? "output" with
            | some outPath => IO.FS.writeFile outPath (jsonOut ++ "\n")
            | none => IO.println jsonOut
            return 0
        catch e =>
          IO.eprintln s!"E120_ENVIRONMENT_LOAD_FAILURE: {e}"
          return 3

      else if cmd == "extract-source" then
        let some filePath := flags.get? "file" | do
          IO.eprintln "E200_MISSING_FLAG: --file is required for extract-source"
          return 2
        let some declStr := flags.get? "declaration" | do
          IO.eprintln "E200_MISSING_FLAG: --declaration is required for extract-source"
          return 2
        let modStr := flags.getD "module-name" "InlineSource"
        try
          let src ← IO.FS.readFile filePath
          let res ← Gloss.extractFromSource src (parseName declStr) filePath modStr cfg
          match res with
          | .error diag =>
            IO.eprintln s!"{diag.code}: {diag.message}"
            return 3
          | .ok rawIr =>
            let ir := Gloss.normalize rawIr { profile := profile }
            let jsonOut := Gloss.IR.toCanonicalJsonString ir
            match flags.get? "output" with
            | some outPath => IO.FS.writeFile outPath (jsonOut ++ "\n")
            | none => IO.println jsonOut
            return 0
        catch e =>
          IO.eprintln s!"E120_SOURCE_ELABORATION_FAILURE: {e}"
          return 3

      else if cmd == "batch" then
        let some modCsv := flags.get? "module" | do
          IO.eprintln "E200_MISSING_FLAG: --module is required for batch"
          return 2
        let some manifestPath := flags.get? "manifest" | do
          IO.eprintln "E200_MISSING_FLAG: --manifest is required for batch"
          return 2
        let some outPath := flags.get? "output" | do
          IO.eprintln "E200_MISSING_FLAG: --output is required for batch"
          return 2
        try
          let env ← Gloss.Compat.loadEnvironment (parseModules modCsv)
          let manifestText ← IO.FS.readFile manifestPath
          let declLines := (manifestText.splitOn "\n").map Gloss.Compat.trimStr |>.filter (fun l => !l.isEmpty && !l.startsWith "#")
          let handle ← IO.FS.Handle.mk outPath .write
          let mut failures : Nat := 0
          for dStr in declLines do
            let res ← Gloss.Compat.runMetaInEnv env "<batch>" (Gloss.extractDeclaration env (parseName dStr) cfg)
            match res with
            | .ok rawIr =>
              let ir := Gloss.normalize rawIr { profile := profile }
              handle.putStrLn (Gloss.IR.toCanonicalJsonString ir)
            | .error diag =>
              failures := failures + 1
              IO.eprintln s!"{dStr}: {diag.code}: {diag.message}"
          handle.flush
          if failures > 0 then
            return 3
          return 0
        catch e =>
          IO.eprintln s!"E120_BATCH_FAILURE: {e}"
          return 3

      else if cmd == "render" then
        let some inputPath := flags.get? "input" | do
          IO.eprintln "E200_MISSING_FLAG: --input is required for render"
          return 2
        let mode := flags.getD "mode" "canonical"
        let fmt := flags.getD "format" "json"
        let verbosity := flags.getD "verbosity" "standard"
        let disallowPartial := (flags.getD "disallow-partial" "false") == "true"
        if mode != "canonical" && mode != "spoken" then
          IO.eprintln s!"E202_UNSUPPORTED_LEAN_RENDER_MODE: '{mode}' (supported in Lean CLI: canonical, spoken)"
          return 2
        if fmt != "json" && fmt != "text" then
          IO.eprintln s!"E203_INVALID_FORMAT: '{fmt}' (expected json or text)"
          return 2
        let rawText ←
          try IO.FS.readFile inputPath
          catch e =>
            IO.eprintln s!"E204_INPUT_READ_ERROR: {e}"
            return 2
        match Json.parse rawText with
        | .error parseErr =>
          IO.eprintln s!"E400_INVALID_JSON: {parseErr}"
          return 4
        | .ok jObj =>
          match Gloss.IR.fromJson jObj with
          | .error irErr =>
            if irErr.startsWith "E160" then
              IO.eprintln irErr
              return 7
            else
              IO.eprintln s!"E401_SCHEMA_ERROR: {irErr}"
              return 4
          | .ok ir =>
            let rendering :=
              if mode == "spoken" then
                (Gloss.Render.spoken ir verbosity).1
              else
                Gloss.Render.canonical ir
            if disallowPartial && rendering.faithfulnessStatus == "partial" then
              IO.eprintln "E500_DISALLOWED_PARTIAL_RENDERING: Artifact contains unrendered/opaque nodes."
              return 5
            let outPayload :=
              if fmt == "text" then rendering.text
              else Gloss.Render.toCanonicalJsonString rendering
            match flags.get? "output" with
            | some outPath => IO.FS.writeFile outPath (outPayload ++ "\n")
            | none => IO.println outPayload
            return 0

      else if cmd == "trace-source" then
        let some filePath := flags.get? "file" | do
          IO.eprintln "E200_MISSING_FLAG: --file is required for trace-source"
          return 2
        let declStr := flags.getD "declaration" "Unknown"
        try
          let src ← IO.FS.readFile filePath
          let (_, trees, diags) ← Gloss.Compat.elaborateSourceWithInfoTrees src filePath
          if let some err := diags.find? (fun d => d.severity == "error") then
            IO.eprintln s!"{err.code}: {err.message}"
            return 3
          let steps ← Gloss.Compat.collectTacticSteps trees
          let mut stepJsons : Array Json := #[]
          for h : idx in [0:steps.size] do
            let st := steps[idx]
            let spJson :=
              match st.startByte, st.endByte with
              | some sb, some eb => Json.mkObj [("file", Json.str filePath), ("start_byte", toJson sb), ("end_byte", toJson eb)]
              | _, _ => Json.null
            stepJsons := stepJsons.push <| Json.mkObj [
              ("index", toJson idx),
              ("tactic", Json.str st.tacticSyntax),
              ("source_span", spJson),
              ("before", Json.mkObj [("goals_text", Json.str st.goalsBeforeText), ("goal_count", toJson st.goalsBeforeCount)]),
              ("after", Json.mkObj [("goals_text", Json.str st.goalsAfterText), ("goal_count", toJson st.goalsAfterCount)]),
              ("delta", Json.mkObj [
                ("elaborator", Json.str st.elaboratorName),
                ("goal_count_delta", toJson (Int.ofNat st.goalsAfterCount - Int.ofNat st.goalsBeforeCount))
              ]),
              ("narrations", Json.arr #[]),
              ("warnings", Json.arr #[])
            ]
          let traceObj := Gloss.Json.canonicalizeJson <| Json.mkObj [
            ("schema_version", Json.str Gloss.schemaVersion),
            ("declaration", Json.str declStr),
            ("toolchain", Json.mkObj [("lean_version", Json.str Gloss.supportedLeanVersion)]),
            ("steps", Json.arr stepJsons)
          ]
          let outStr := Gloss.Json.renderCanonical traceObj
          match flags.get? "output" with
          | some outPath => IO.FS.writeFile outPath (outStr ++ "\n")
          | none => IO.println outStr
          return 0
        catch e =>
          IO.eprintln s!"E180_TRACE_FAILURE: {e}"
          return 3

      else
        IO.eprintln s!"E200_UNKNOWN_COMMAND: Unknown subcommand '{cmd}'"
        pure 2
