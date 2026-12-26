return function()
  return Column {
    Column { port="pages", visible="page1", gap=12,
      Text("Documents by status","brand"), Column {slot="progress"} },
    Column { port="pages", visible="page4", gap=12,
      Text("Documents by reviewer","brand"), Column {slot="people"} }
  }
end
