return function(keys, selected)
  if keys then return Selected("entries", keys, selected) end
  return Column {
    Row { port="selection", active="call", Row {source="entries", dataKey=1}, Row {channel="pick"} },
    Column { port="report", source="entries", visible="pickEmpty" },
    Column { port="report", source="selection", hidden="pickEmpty" },
    Column { port="finished", source="report", selectBy="equal", tag="Done" },
    Column { port="complete", source="entries", selectBy="equal", tag="Done" }
  }
end
