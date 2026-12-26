local function Button(key, title)
  return Row { onClick=key, label=title, px=14, high=44, icon=0 }
end
return function()
  return Column {
    Row { port="toggleRail", minWidth="720", hidden="rails", Button("s","Collapse sidebar") },
    Row { port="toggleRail", minWidth="720", visible="rails", Button("s","Expand sidebar") },
    Row { port="toggleRail", maxWidth="720", hidden="railm", Button("m","Expand sidebar") },
    Row { port="toggleRail", maxWidth="720", visible="railm", Button("m","Collapse sidebar") }
  }
end
