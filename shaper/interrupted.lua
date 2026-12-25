print(string.rep("x",9200))
local code = assert(load(string.dump(assert(loadfile('code.lua')),true)))
assert(debug.getinfo(code, "S").source=="=?")
code()
print("after the call")
while true do end
