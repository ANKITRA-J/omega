module queue_proof(input clk);
    (* anyseq *) reg [3:0] requests;
    (* anyseq *) reg [127:0] words;
    (* anyseq *) reg pop;
    wire [3:0] grants;
    wire [2:0] used;
    wire valid;
    wire [31:0] head;
    reg started=0;
    wire [1:0] first,rd,wr;
    wire [31:0] slot [0:3];
    omega_queue dut(.clk(clk),.reset(!started),.requests(requests),.words(words),
        .pop(pop),.grants(grants),.valid(valid),.head(head),.used(used),
        .first(first),.rd(rd),.wr(wr),
        .\mem[0] (slot[0]), .\mem[1] (slot[1]), .\mem[2] (slot[2]), .\mem[3] (slot[3]));
    wire push=|grants;
    reg [2:0] pending=0;
    (* anyconst *) reg [1:0] owner;
    wire [1:0] remaining=owner-first;
    // One arbitrary bit of each token. A shifting reference FIFO is
    // independent of the implementation's two circular pointers.
    (* anyconst *) reg [4:0] bit_no;
    reg [3:0] expected;
    wire take=valid && pop;
    wire accepted=grants[0] ? words[bit_no] : grants[1] ? words[32+bit_no] :
                  grants[2] ? words[64+bit_no] : words[96+bit_no];
    wire [3:0] shifted=take ? (expected>>1) : expected;
    wire [2:0] tail=used-take;
    wire [3:0] stored={slot[3][bit_no],slot[2][bit_no],slot[1][bit_no],slot[0][bit_no]};
    wire [7:0] repeated={stored,stored};
    wire [3:0] ordered=repeated>>rd;
    wire [3:0] occupied=(1<<used)-1;
    // Eligible arbitration opportunities, not time spent behind a full queue.
    always @(posedge clk) begin
        started<=1;
        if(started) begin
            assert(used<=4);
            assert(((ordered ^ expected) & occupied)==0);
            if(valid) assert(head[bit_no]==expected[0]);
            expected<=shifted;
            if(push) expected[tail[1:0]]<=accepted;
            assert(valid==(used!=0));
            assert((grants & ~requests)==0);
            assert((grants & (grants-1'b1))==0);
            assert(push==((|requests) && used<4));
            if($past(started)) begin
                case({$past(push),$past(pop && valid)})
                  1: assert(used==$past(used)-1);
                  2: assert(used==$past(used)+1);
                  default: assert(used==$past(used));
                endcase
            end
            if(!requests[owner] || grants[owner]) pending<=0;
            else if(used<4) pending<=pending+1;
            assert(wr==(rd+used[1:0]));
            assert(pending<4);
            assert(pending+{1'b0,remaining}<=3);
            if($past(started && valid && !pop)) assert(head==$past(head));
            cover(used==4 && pop);
            cover(pending==3 && grants[owner]);
        end
    end
endmodule
