return function()
  return Column {
    Column { port="selection", source="entries", selectBy="member", channel="pick" },
    Column { port="report", source="entries", visible="pickEmpty" },
    Column { port="report", source="selection", hidden="pickEmpty" },
    Column { port="finished", source="report", selectBy="equal", tag="Done" },
    Column { port="complete", source="entries", selectBy="equal", tag="Done" }
  }
end
