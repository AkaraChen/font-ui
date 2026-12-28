-- Do not evaluate a hidden component, even to ask for its arguments.
return function(visible, callable)
  if visible == "0" then return Column{} end
  if callable == "1" then
    return Column {Row {active="resolve"}, Row {active="project"}}
  end
  return Column {Row {active="project"}}
end
