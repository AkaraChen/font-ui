return function()
  return Column {
    Column { port="selection", source="entries", channel="pick" },
    Column { port="report", source="entries", visible="pickEmpty" },
    Column { port="report", source="selection", hidden="pickEmpty" },
    Column { port="finished", source="report", tag="Done" },
    Column { port="complete", source="entries", tag="Done" },
    Column { port="projects", source="entries", hidden="filterx" },
    Column { port="projects", source="entries", visible="filterx", inactive="Done" }
  }
end
