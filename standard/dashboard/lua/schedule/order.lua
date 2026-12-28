-- Traversal is a list of inclusive runs. A single column is still a
-- valid reference. Reversing measurement leaves storage order intact.
return function(count, direction)
  local n = tonumber(count)
  if direction == "reverse" then
    return Column {Row {column=n, high=1, shift=-1}}
  end
  return Column {Row {column=1, high=n, shift=1}}
end
