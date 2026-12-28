-- A call may request more bindings. Only its last result is mounted.
return function(stage)
  if stage == "call" then
    return Column {Row {active="arguments", Row {active="argument"}},
      Row {active="invoke"}}
  end
  return Column {}
end
