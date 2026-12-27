-- Reopen a delivered project natively and write what Ardour loaded (v1.1's readback, extended).
-- usage: luasession native_readback.lua <session-dir> <snapshot> <out.tsv> <save-as|read-only>
-- Lines (tab-separated):
--   plugin    <type> <unique-id> <name>                      every plugin this Ardour can load
--   processor <route> <index> <kind> <active> <type> <unique-id> <in-audio> <in-midi> <out-audio> <out-midi> <name>
--             kind: unknown (a plugin Ardour could not load), insert (a loaded plugin), other
--   note      <route> <region> <start> <end> <channel> <note> <velocity> <off-velocity>
--   region    <route> <region> <notes> <position> <length> <muted>
local session = load_session(arg[1], arg[2])
assert(session)
sleep(60)  -- v1.1 waited 6 s; saving or closing while soundfonts load can crash Ardour
local output = assert(io.open(arg[3], "w"))
local function clean(text)
    return (tostring(text):gsub("[\t\n]", " "))
end
for info in ARDOUR.LuaAPI.list_plugins():iter() do
    output:write(string.format("plugin\t%d\t%s\t%s\n", info.type, clean(info.unique_id), clean(info.name)))
end
local routes = Session:get_routes()
for route in routes:iter() do
    local index = 0
    while true do
        local processor = route:nth_processor(index)
        if processor:isnil() then break end
        local kind, ptype, uid = "other", "", ""
        local ia, im, oa, om = 0, 0, 0, 0
        if not processor:to_unknownprocessor():isnil() then
            kind = "unknown"
        else
            local insert = processor:to_insert()
            if not insert:isnil() then
                kind = "insert"
                local plugin = insert:plugin(0)
                ptype = tostring(insert:type())
                uid = plugin:unique_id()
                local input, out = insert:natural_input_streams(), insert:natural_output_streams()
                ia, im, oa, om = input:n_audio(), input:n_midi(), out:n_audio(), out:n_midi()
            end
        end
        output:write(string.format("processor\t%s\t%d\t%s\t%s\t%s\t%s\t%d\t%d\t%d\t%d\t%s\n",
            clean(route:name()), index, kind, tostring(processor:active()), ptype, clean(uid),
            ia, im, oa, om, clean(processor:name())))
        index = index + 1
    end
    local track = route:to_track()
    if not track:isnil() then
        local playlist = track:playlist()
        local regions = playlist:region_list()
        for region in regions:iter() do
            local midi = region:to_midiregion()
            assert(not midi:isnil())
            local count = 0
            local model = midi:model()
            local notes = ARDOUR.LuaAPI.note_list(model)
            for note in notes:iter() do
                output:write(string.format("note\t%s\t%s\t%.0f\t%.0f\t%d\t%d\t%d\t%d\n", route:name(), region:name(), note:time():to_double() * 1920, (note:time():to_double() + note:length():to_double()) * 1920, note:channel(), note:note(), note:velocity(), note:off_velocity()))
                count = count + 1
            end
            output:write(string.format("region\t%s\t%s\t%d\t%d\t%d\t%s\n", route:name(), region:name(), count, region:position(), region:length(), tostring(region:muted())))
        end
    end
end
output:close()
if arg[4] ~= "read-only" then
    assert(Session:save_state(arg[4], false, false, false) == 0)
end
Session:close()
print("MIGRATION_NATIVE_REOPEN_OK")
