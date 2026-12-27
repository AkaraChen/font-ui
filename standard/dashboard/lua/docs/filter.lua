-- Both summaries and the project list share the status column. A
-- predicate keeps a reference, including its original click callback.
return function(status, exclude)
  if status then
    if exclude then return Keep(status ~= "Done") end
    return Keep(status == "Done")
  end
  return Column {
    Where("finished", "report", 3),
    Where("complete", "entries", 3),
    Column { port="projects", source="entries", hidden="filterx" },
    Column { port="projects", source="entries", visible="filterx", active="each",
      Row {column=3}, Text("except") }
  }
end
