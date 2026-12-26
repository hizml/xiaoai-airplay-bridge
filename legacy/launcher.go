// Build a small Linux image which fetches the pinned upstream only on first start.
package main
import (
 "archive/zip"
 "crypto/sha256"
 "fmt"
 "io"
 "log"
 "net/http"
 "os"
 "syscall"
 "time"
)
const release="https://github.com/philippe44/AirConnect/releases/download/1.12.8/AirConnect-1.12.8.zip"
const archiveHash="c2564d91fa2f64b2c0a0d28fa3a1b8fd42f2f13e72b2662cc7e49fd0ef42e70b"
const exe="/cache/airupnp"
const member="airupnp-linux-x86_64-static"
const binaryHash="de9ae39eca0d717a99b280fb0aaf57772d9c084ad285f5b7b798471182457ac6"
func must(err error){if err!=nil{log.Fatal(err)}}
func verified(path,want string)bool{
 f,err:=os.Open(path);if err!=nil{return false};defer f.Close()
 h:=sha256.New();_,err=io.Copy(h,f);return err==nil&&fmt.Sprintf("%x",h.Sum(nil))==want
}
func save(path string, r io.Reader,limit int64,want string){
 f,err:=os.OpenFile(path,os.O_CREATE|os.O_TRUNC|os.O_WRONLY,0700);must(err)
 _,err=io.Copy(f,io.LimitReader(r,limit));must(err);must(f.Close())
 if !verified(path,want){log.Fatal("SHA-256 mismatch")}
}
func install(){
 z:="/input/AirConnect-1.12.8.zip"
 if _,err:=os.Stat(z);os.IsNotExist(err){
  log.Print("Downloading upstream AirConnect 1.12.8")
  client:=http.Client{Timeout:5*time.Minute}
  resp,err:=client.Get(release);must(err);defer resp.Body.Close()
  if resp.StatusCode!=200{log.Fatal(resp.Status)}
  z="/cache/upstream.zip";defer os.Remove(z)
  save(z,resp.Body,128<<20,archiveHash)
 } else if !verified(z,archiveHash){log.Fatal("Offline ZIP checksum mismatch")}
 r,err:=zip.OpenReader(z);must(err);defer r.Close()
 for _,f:=range r.File{
  if f.Name!=member{continue}
  src,err:=f.Open();must(err);defer src.Close()
  save(exe+".new",src,16<<20,binaryHash);must(os.Rename(exe+".new",exe));return
 }
 log.Fatal("Missing executable")
}
func main(){
 if !verified(exe,binaryHash){install()}
 must(syscall.Exec(exe,append([]string{exe},os.Args[1:]...),os.Environ()))
}
