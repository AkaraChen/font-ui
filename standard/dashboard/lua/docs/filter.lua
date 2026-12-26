return function()
  return Column {
    Column { port="projects", source="entries", hidden="filterx" },
    Column { port="projects", source="entries", visible="filterx", selectBy="except", tag="Done" }
  }
end
