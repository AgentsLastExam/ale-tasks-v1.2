#include <lv2/core/lv2.h>
#include <lv2/atom/forge.h>
#include <lv2/atom/util.h>
#include <lv2/midi/midi.h>
#include <lv2/patch/patch.h>
#include <lv2/urid/urid.h>
#include <lv2/worker/worker.h>
#include <dlfcn.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <vector>

struct Host { std::map<std::string, uint32_t> ids; std::vector<char> work, response; };
static uint32_t map_uri(void* h, const char* uri) {
  Host* host=(Host*)h; auto x=host->ids.find(uri);
  if(x!=host->ids.end()) return x->second;
  uint32_t id=host->ids.size()+1;host->ids.emplace(uri,id);return id;
}
static LV2_Worker_Status schedule(void* h,uint32_t n,const void* bytes){
  Host* host=(Host*)h;auto p=(const char*)bytes;host->work.assign(p,p+n);return LV2_WORKER_SUCCESS;
}
static LV2_Worker_Status respond(void* h,uint32_t n,const void* bytes){
  Host* host=(Host*)h;auto p=(const char*)bytes;host->response.assign(p,p+n);return LV2_WORKER_SUCCESS;
}
static void midi(LV2_Atom_Forge* f,uint32_t id,int frame,const std::vector<uint8_t>& data){
  lv2_atom_forge_frame_time(f,frame);lv2_atom_forge_atom(f,data.size(),id);lv2_atom_forge_write(f,data.data(),data.size());
}
int main(int argc,char** argv){
 if(argc!=4)return 2;
 void* library=dlopen(argv[1],RTLD_NOW|RTLD_LOCAL);if(!library){fprintf(stderr,"dlopen: %s\n",dlerror());return 3;}
 auto get=(const LV2_Descriptor* (*)(uint32_t))dlsym(library,"lv2_descriptor");
 if(!get)return 4;const LV2_Descriptor* descriptor=get(0);
 if(!descriptor || strcmp(descriptor->URI,"urn:private:r08:fluid-dynamic"))return 5;
 Host host;LV2_URID_Map mapper{&host,map_uri};LV2_Worker_Schedule worker{&host,schedule};
 LV2_Feature map_feature{LV2_URID__map,&mapper},worker_feature{LV2_WORKER__schedule,&worker};
 const LV2_Feature* features[]={&map_feature,&worker_feature,nullptr};
 LV2_Handle instance=descriptor->instantiate(descriptor,44100,"/tmp",features);if(!instance)return 6;
 auto iface=(const LV2_Worker_Interface*)descriptor->extension_data(LV2_WORKER__interface);if(!iface)return 7;
 constexpr int frames=512;alignas(8) uint8_t in[16384], out[16384];float left[frames],right[frames];
 float params[17]={};params[4]=0;params[5]=1;params[6]=0.5;params[7]=0.5;params[8]=10;params[9]=0.1;params[10]=1;params[11]=1;params[12]=1;params[13]=0;params[14]=0;params[15]=0;params[16]=1;
 descriptor->connect_port(instance,0,in);descriptor->connect_port(instance,1,out);
 descriptor->connect_port(instance,2,left);descriptor->connect_port(instance,3,right);
 for(int i=4;i<=16;i++)descriptor->connect_port(instance,i,&params[i]);
 auto miditype=map_uri(&host,LV2_MIDI__MidiEvent);
 LV2_Atom_Forge forge;lv2_atom_forge_init(&forge,&mapper);
 auto start=[&](){std::memset(in,0,sizeof(in));std::memset(out,0,sizeof(out)); ((LV2_Atom*)out)->size=sizeof(out);lv2_atom_forge_set_buffer(&forge,in,sizeof(in));};
 auto invoke=[&](){descriptor->run(instance,frames);};
 start();LV2_Atom_Forge_Frame sequence,obj;
 lv2_atom_forge_sequence_head(&forge,&sequence,0);lv2_atom_forge_frame_time(&forge,0);
 lv2_atom_forge_object(&forge,&obj,0,map_uri(&host,LV2_PATCH__Set));
 lv2_atom_forge_key(&forge,map_uri(&host,LV2_PATCH__property));lv2_atom_forge_urid(&forge,map_uri(&host,"urn:private:r08:fluid-dynamic:sf2file"));
 lv2_atom_forge_key(&forge,map_uri(&host,LV2_PATCH__value));lv2_atom_forge_path(&forge,argv[2],strlen(argv[2]));
 lv2_atom_forge_pop(&forge,&obj);lv2_atom_forge_pop(&forge,&sequence);invoke();
 if(host.work.empty())return 8;
 if(iface->work(instance,respond,&host,host.work.size(),host.work.data())!=LV2_WORKER_SUCCESS)return 9;
 if(iface->work_response(instance,host.response.size(),host.response.data())!=LV2_WORKER_SUCCESS)return 10;
 FILE* f=fopen(argv[3],"wb");if(!f)return 11;
 size_t nonzero=0;
 float peak=0;
 for(int block=0;block<64;block++){
   start();lv2_atom_forge_sequence_head(&forge,&sequence,0);
   if(block==0){midi(&forge,miditype,0,{0xb0,0,0});midi(&forge,miditype,0,{0xb0,32,0});midi(&forge,miditype,0,{0xc0,0});midi(&forge,miditype,0,{0x90,60,100});}
   if(block==4){midi(&forge,miditype,64,{0xb0,11,60});midi(&forge,miditype,128,{0xe0,0,80});}
   if(block==12){midi(&forge,miditype,30,{0xb0,64,127});midi(&forge,miditype,64,{0x80,60,0});midi(&forge,miditype,128,{0x90,67,90});}
   if(block==28){midi(&forge,miditype,0,{0xb0,64,0});midi(&forge,miditype,128,{0x80,67,0});}
   lv2_atom_forge_pop(&forge,&sequence);invoke();
   for(int i=0;i<frames;i++){
     if(!std::isfinite(left[i]) || !std::isfinite(right[i]))return 12;
     nonzero+=(left[i]!=0)+(right[i]!=0);
     peak=std::max(peak,std::max(std::abs(left[i]),std::abs(right[i])));
   }
   if(fwrite(left,sizeof(float),frames,f)!=frames || fwrite(right,sizeof(float),frames,f)!=frames)return 13;
 }
 if(fclose(f)!=0)return 13;
 descriptor->cleanup(instance);dlclose(library);
 fprintf(stderr,"Nonzero samples: %zu; peak: %.9g\n",nonzero,peak);
 return nonzero>1000 && peak>1e-6 ? 0 : 14;
}
