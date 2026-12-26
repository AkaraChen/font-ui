local function Bar(w, content)
  return Column { wide=w, fill="panel", stretch=1, Column { slot=content } }
end
return function()
  return Column {
    Row { port="rail", stretch=1, above="720", hidden="rails", Bar("248","expanded"), Column {wide=1, stretch=1, fill="border"} },
    Row { port="rail", stretch=1, above="720", visible="rails", slot="mini" },
    Row { port="rail", stretch=1, below="720", visible="railm", slot="mini" },
    Row { port="mini", stretch=1, Bar(56,"compact"), Column {wide=1, stretch=1, fill="border"} }
  }
end
