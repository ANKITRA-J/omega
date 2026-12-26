// Decode the capture as an independent listener. No DUT or assembler imports.
#include <algorithm>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

static void check(bool ok, const char* what) {
    if (!ok) throw std::runtime_error(what);
}
struct Row {
    int t, input, out, oe, irq;
    int rx() const { return (input >> 4) & 1; }
    int cs() const { return !(oe & 8) || (out & 8); }
    int sck() const { return (out >> 1) & 1; }
};
int main(int argc, char** argv) try {
    check(argc==2, "supply the pin capture");
    std::ifstream file(argv[1]);
    std::string line;
    check(bool(std::getline(file,line)) && line=="t,input,drive,oe,irq","bad header");
    std::vector<Row> v;
    int low=0, fault=-1;
    while (std::getline(file,line)) {
        std::replace(line.begin(),line.end(),',',' ');
        std::istringstream is(line);
        Row r{};
        check(bool(is>>r.t>>r.input>>r.out>>r.oe>>r.irq),"malformed row");
        check(r.t==int(v.size()),"missing sample");
        check(!(r.out & r.oe & 4),"open drain driven high");
        if (r.oe&4) ++low;
        if (r.irq && fault<0) fault=r.t;
        if (fault>=0) check(r.irq && !(r.oe&4),"fault not latched or pin not released");
        v.push_back(r);
    }
    check(low==6 && fault>0 && !v.at(fault).cs() && (v.at(fault-1).oe&4),"veto not at transfer");
    int frames=0;
    const int n=int(v.size());
    for (int i=1; i<n;) {
        if (v[i].rx() || !v[i-1].rx()) { ++i; continue; }
        int end=i;
        while (end<n && !v[end].rx()) ++end;
        const int p=end-i;
        check(p>=24 && i+20*p<n,"bad training period");
        auto bit=[&](int k){ return v.at(i+k*p+p/2).rx(); };
        for (int k=0; k<10; ++k) check(bit(k)==(k&1),"missing 55 sync");
        check(!bit(10) && bit(19),"bad UART framing");
        int tx=0;
        for (int k=0; k<8; ++k) tx|=bit(k+11)<<k;
        i+=19*p;
        while (i<n && v[i].cs()) ++i;
        int last=-1, edges=0, rx=0;
        while(i<n && !v[i].cs()) {
            if (v[i-1].sck()!=v[i].sck()) {
                check(last<0 || i-last==p/2,"SPI rate mismatch");
                check((v[i].oe&11)==11,"missing SPI driver");
                if (v[i].sck()) rx=(rx<<1)|(v[i].out&1);
                last=i; ++edges;
            }
            ++i;
        }
        check(edges==16 && rx==tx && i<n,"incomplete or corrupt transfer");
        std::cout<<"UART "<<p<<" cycles, SPI half "<<p/2<<", received "<<rx<<"\n";
        ++frames;
    }
    check(frames==4,"frame count mismatch");
    std::cout<<"Veto at cycle "<<fault<<", all four transfers intact\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<"\n";
    return 1;
}
