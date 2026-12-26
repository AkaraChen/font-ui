return function()
  return Column {port="share", padding=18, radius=12, outline="border", gap=6, Text("Mobile share","muted"),
        Row {source="samples", column=3, summary="percent", divisor="23", shift=2, Text("","large")} }
end
