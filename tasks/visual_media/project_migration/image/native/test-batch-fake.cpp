#include <cstdlib>
#include <iostream>
#include <string>
#include "ardour/export_pointers.h"
#include "pbd/xml++.h"

namespace ARDOUR {
class ExportTimespan {};
class ExportChannelConfiguration { public: int id; bool configured; };
class ExportFormatSpecification {};
class ExportFilename { public: std::string folder; };
}
namespace AudioGrapher { class BroadcastInfo {}; }
using namespace ARDOUR;

extern "C" ExportChannelConfigPtr fake_factory(void*)
    asm("_ZN6ARDOUR20ExportElementFactory18add_channel_configEv");
extern "C" bool fake_queue(void*, ExportTimespanPtr, ExportChannelConfigPtr,
                           ExportFormatSpecPtr, ExportFilenamePtr, BroadcastInfoPtr)
    asm("_ZN6ARDOUR13ExportHandler17add_export_configENS_19ComparableSharedPtrINS_14ExportTimespanEEEN5boost10shared_ptrINS_26ExportChannelConfigurationEEENS5_INS_25ExportFormatSpecificationEEENS5_INS_14ExportFilenameEEENS5_IN12AudioGrapher13BroadcastInfoEEE");
extern "C" ExportFilenamePtr fake_copy(void*, ExportFilenamePtr)
    asm("_ZN6ARDOUR20ExportElementFactory17add_filename_copyEN5boost10shared_ptrINS_14ExportFilenameEEE");
extern "C" int fake_set_channels(void*, const XMLNode&)
    asm("_ZN6ARDOUR26ExportChannelConfiguration9set_stateERK7XMLNode");
extern "C" bool fake_valid(const void*)
    asm("_ZNK6ARDOUR26ExportChannelConfiguration23all_channels_have_portsEv");
extern "C" bool fake_folder(void*, std::string)
    asm("_ZN6ARDOUR14ExportFilename10set_folderENSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEE");

#ifdef BUILD_STUB
XMLNode::XMLNode(const std::string& name) : _name(name), _is_content(false) {}
XMLNode::~XMLNode() {}
XMLTree::XMLTree(const std::string& path, bool)
    : _filename(path), _root(std::getenv("FAKE_BAD_CONFIG") ? nullptr : new XMLNode("fake")),
      _doc(nullptr), _compression(0) {}
XMLTree::~XMLTree() { delete _root; }

extern "C" ExportChannelConfigPtr fake_factory(void*) {
    static int next = 0;
    ExportChannelConfigPtr result(new ExportChannelConfiguration{++next, false});
    return result;
}
extern "C" ExportFilenamePtr fake_copy(void*, ExportFilenamePtr original) {
    return ExportFilenamePtr(new ExportFilename(*original));
}
extern "C" int fake_set_channels(void* channels, const XMLNode& node) {
    if (node.name() != "fake") return -1;
    static_cast<ExportChannelConfiguration*>(channels)->configured = true;
    return 0;
}
extern "C" bool fake_valid(const void* channels) {
    return static_cast<const ExportChannelConfiguration*>(channels)->configured;
}
extern "C" bool fake_folder(void* filename, std::string folder) {
    static_cast<ExportFilename*>(filename)->folder = folder;
    return true;
}
extern "C" bool fake_queue(void*, ExportTimespanPtr time, ExportChannelConfigPtr channels,
                           ExportFormatSpecPtr format, ExportFilenamePtr filename, BroadcastInfoPtr broadcast) {
    if (!time || !channels || !format || !filename || !broadcast) return false;
    std::cout << "FAKE_QUEUE " << channels->id << ' ' << channels->configured
              << ' ' << filename->folder << std::endl;
    return !std::getenv("FAKE_FAIL_QUEUE");
}
#else
int main(int argc, char** argv) {
    if (argc != 2) return 1;
    int factory = 42, handler = 43;
    ExportChannelConfigPtr channels(new ExportChannelConfiguration{0, false});
    if (std::string(argv[1]) != "no-factory") channels = fake_factory(&factory);
    ExportTimespanPtr time(new ExportTimespan);
    ExportFormatSpecPtr format(new ExportFormatSpecification);
    ExportFilenamePtr filename(new ExportFilename{"original"});
    BroadcastInfoPtr broadcast(new AudioGrapher::BroadcastInfo);
    if (!fake_queue(&handler, time, channels, format, filename, broadcast)) return 2;
    std::cout << "RETURN true" << std::endl;
}
#endif
